"""A fake Zigbee dongle on a pseudo-terminal, with one bulb and one remote behind it.

The serial line, the EZSP frames and the Zigbee messages are decoded and built with the types of
bellows and zigpy, so a driver that talks to this talks to what those libraries expect.

As a library: Simulator(link).start(), then its methods from any thread.
Alone: python ref/zigbee_sim.py LINK [EZSP VERSION], then one command per line, as `press left`,
`silent bulb`, `back bulb`, `corrupt`, `unplug`, `plug`, `announce bulb`.
"""

import binascii
import heapq
import itertools
import os
import pty
import select
import sys
import threading
import time
import tty

import bellows.ash as ash
import bellows.types as t
from bellows.ezsp import v13, v14, v16, v17, v18, v19
import zigpy.types as zt
from zigpy.zcl import Cluster, foundation as f
import zigpy.zcl.clusters  # noqa: F401 (fills the registry of clusters)
import zigpy.zdo.types as zdo_t

COMMANDS = {
    13: v13.EZSPv13.COMMANDS,
    14: v14.EZSPv14.COMMANDS,
    16: v16.EZSPv16.COMMANDS,
    17: v17.EZSPv17.COMMANDS,
    18: v18.EZSPv18.COMMANDS,
    19: v19.EZSPv19.COMMANDS,
}

COORDINATOR = zt.EUI64.convert("e4:06:bf:ff:fe:00:00:03")
BULB = zt.EUI64.convert("08:dd:eb:ff:fe:00:00:01")
REMOTE = zt.EUI64.convert("d4:48:67:ff:fe:00:00:02")
IKEA = 0x117C

# Commands that would form, leave or erase a network, or change its keys. A driver that sends one
# of them has a serious fault, so they are kept aside for the tests.
FORBIDDEN = {
    "formNetwork", "leaveNetwork", "joinNetwork", "joinNetworkDirectly", "findAndRejoinNetwork",
    "setInitialSecurityState", "setKeyTableEntry", "eraseKeyTableEntry", "clearKeyTable",
    "addOrUpdateKeyTableEntry", "importKey", "importLinkKey", "importTransientKey", "setTokenData",
    "tokenFactoryReset", "broadcastNextNetworkKey", "broadcastNetworkKeySwitch", "setToken",
    "setMfgToken", "clearStoredBeacons", "resetToFactoryDefaults", "addTransientLinkKey",
    "clearTransientLinkKeys", "becomeTrustCenter", "launchStandaloneBootloader",
}


def empty(kind):
    """The zero value of a field."""
    length = getattr(kind, "_length", None)
    if issubclass(kind, zt.Struct):
        return kind(**{field.name: empty(field.type) for field in kind.fields})
    if issubclass(kind, bytes):
        return kind(bytes(length or 0))
    if issubclass(kind, list):
        return kind([empty(kind._item_type) for _ in range(length or 0)])
    return kind(0)


class Device:
    """What both simulated devices share: an address, attributes, and answers to ZDO and ZCL."""

    def __init__(self, sim, name, ieee, nwk, sleepy, attributes):
        self.sim, self.name, self.ieee, self.nwk, self.sleepy = sim, name, ieee, nwk, sleepy
        self.attributes = attributes  # (cluster, attribute) -> [type, value]
        self.reachable = True
        self.unreliable = 0  # how many of the next messages to it get lost
        self.failing = {}  # (cluster, command) -> status of its answer
        self.sequence = 0x40

    def next_sequence(self):
        self.sequence = (self.sequence + 1) % 256
        return self.sequence

    def value(self, cluster, attribute):
        return self.attributes[cluster, attribute][1]

    def put(self, cluster, attribute, value):
        self.attributes[cluster, attribute][1] = value

    def say(self, cluster, data, endpoint=1, profile=0x0104, broadcast=False):
        """A message from the device to the coordinator."""
        if self.reachable:
            self.sim.incoming(self, profile, cluster, endpoint, endpoint, data, broadcast)

    def zcl(self, cluster, command, payload=b"", *, general=False, tsn=None, server=True,
            maker=None, quiet=True):
        control = f.FrameControl(
            frame_type=f.FrameType.GLOBAL_COMMAND if general else f.FrameType.CLUSTER_COMMAND,
            is_manufacturer_specific=maker is not None,
            direction=f.Direction.Server_to_Client if server else f.Direction.Client_to_Server,
            disable_default_response=quiet,
            reserved=0,
        )
        header = f.ZCLHeader(
            frame_control=control, manufacturer=maker,
            tsn=self.next_sequence() if tsn is None else tsn, command_id=command,
        )
        self.say(cluster, header.serialize() + payload)

    def report(self, cluster, *attributes, server=True):
        body = b""
        for attribute in attributes:
            kind, value = self.attributes[cluster, attribute]
            body += zt.uint16_t(attribute).serialize() + bytes([kind])
            body += f.DataType.from_type_id(kind).python_type(value).serialize()
        self.zcl(cluster, f.GeneralCommand.Report_Attributes, body, general=True, server=server)

    def announce(self):
        body = bytes([self.next_sequence()]) + zt.NWK(self.nwk).serialize() + self.ieee.serialize()
        self.say(zdo_t.ZDOCmd.Device_annce, body + bytes([0x80 if self.sleepy else 0x8E]),
                 endpoint=0, profile=0, broadcast=True)

    def heard(self, aps, data):
        """A message of the coordinator that reached the device."""
        if aps.destinationEndpoint == 0:
            return self.heard_zdo(aps.clusterId, data)
        header, body = f.ZCLHeader.deserialize(data)
        if header.frame_control.frame_type == f.FrameType.GLOBAL_COMMAND:
            return self.heard_general(aps.clusterId, header, body)
        if header.frame_control.direction == f.Direction.Server_to_Client:
            return None
        cluster = Cluster._registry[aps.clusterId]
        definition = cluster.server_commands[header.command_id]
        arguments, rest = definition.schema.deserialize(body)
        assert not rest, (definition, data)
        status = self.failing.get((aps.clusterId, header.command_id), 0)
        answered = False if status else self.obey(aps.clusterId, header, definition.name, arguments)
        if not answered and not header.frame_control.disable_default_response:
            self.zcl(aps.clusterId, f.GeneralCommand.Default_Response,
                     bytes([header.command_id, status]), general=True, tsn=header.tsn)
        return None

    def heard_zdo(self, command, data):
        tsn = data[:1]
        if command in (zdo_t.ZDOCmd.Bind_req, zdo_t.ZDOCmd.Unbind_req):
            answer = b"\x00"
        elif command in (zdo_t.ZDOCmd.NWK_addr_req, zdo_t.ZDOCmd.IEEE_addr_req):
            answer = b"\x00" + self.ieee.serialize() + zt.NWK(self.nwk).serialize()
        elif command & 0x8000 or command == zdo_t.ZDOCmd.Mgmt_Permit_Joining_req:
            return
        else:
            answer = bytes([zdo_t.Status.NOT_SUPPORTED])
        self.say(command | 0x8000, tsn + answer, endpoint=0, profile=0)

    def heard_general(self, cluster, header, body):
        def reply(command, payload):
            self.zcl(cluster, command, payload, general=True, tsn=header.tsn,
                     server=header.frame_control.direction == f.Direction.Client_to_Server)

        if header.command_id == f.GeneralCommand.Read_Attributes:
            payload = b""
            for at in range(0, len(body), 2):
                attribute = int.from_bytes(body[at : at + 2], "little")
                payload += body[at : at + 2]
                if (cluster, attribute) in self.attributes:
                    kind, value = self.attributes[cluster, attribute]
                    payload += bytes([0, kind])
                    payload += f.DataType.from_type_id(kind).python_type(value).serialize()
                else:
                    payload += bytes([f.Status.UNSUPPORTED_ATTRIBUTE])
            reply(f.GeneralCommand.Read_Attributes_rsp, payload)
        elif header.command_id == f.GeneralCommand.Write_Attributes:
            status = self.failing.get((cluster, "write"), 0)
            refused = b""
            while body:
                attribute, kind = int.from_bytes(body[:2], "little"), body[2]
                value, body = f.DataType.from_type_id(kind).python_type.deserialize(body[3:])
                if status:
                    refused += bytes([status]) + zt.uint16_t(attribute).serialize()
                else:
                    self.attributes[cluster, attribute] = [kind, value]
            reply(f.GeneralCommand.Write_Attributes_rsp, refused or b"\x00")
        elif header.command_id == f.GeneralCommand.Configure_Reporting:
            reply(f.GeneralCommand.Configure_Reporting_rsp, b"\x00")

    def obey(self, cluster, header, name, arguments):
        """Run a cluster command. True when it had its own answer."""
        if name == "get_membership":
            self.zcl(cluster, 0x02, b"\xff\x00", tsn=header.tsn)
            return True
        return False


class Bulb(Device):
    """The IKEA bulb: attributes that move with its commands, and the reports ZHA asks for."""

    # Whether the bulb tells of its changes by itself, which some tests turn off.
    talkative = True

    def __init__(self, sim):
        super().__init__(sim, "bulb", BULB, 0x0B37, False, {
            (0, 4): [0x42, "IKEA of Sweden"], (0, 5): [0x42, "TRADFRI bulb E27 CWS globe 806lm"],
            (6, 0): [0x10, 0], (6, 0x4003): [0x30, 255],
            (8, 0): [0x20, 135], (8, 0x10): [0x21, 5], (8, 0x11): [0x20, 255],
            (8, 0x4000): [0x20, 135],
            (0x300, 0): [0x20, 24], (0x300, 1): [0x20, 201], (0x300, 3): [0x21, 38731],
            (0x300, 4): [0x21, 25755], (0x300, 7): [0x21, 285], (0x300, 8): [0x30, 2],
            (0x300, 0xF): [0x18, 0], (0x300, 0x4000): [0x21, 0], (0x300, 0x4001): [0x30, 2],
            (0x300, 0x4002): [0x20, 0], (0x300, 0x400A): [0x19, 31], (0x300, 0x400B): [0x21, 250],
            (0x300, 0x400C): [0x21, 454], (0x300, 0x4010): [0x21, 285],
        })
        self.moving = 0  # the number of the last change of level: a new one stops the old one

    def tell(self, delay, cluster, attribute):
        if self.talkative:
            self.sim.later(delay, lambda: self.report(cluster, attribute))

    def move_level(self, target, tenths):
        self.moving += 1
        mine, start, length = self.moving, self.value(8, 0), tenths / 10

        def step(elapsed):
            if mine != self.moving:
                return
            done = elapsed >= length
            level = target if done else round(start + (target - start) * elapsed / length)
            self.put(8, 0, max(1, level))
            self.tell(0.02, 8, 0)
            if done and target == 0:
                self.put(6, 0, 0)
                self.tell(0.03, 6, 0)

        for second in range(1, int(length) + (0 if length == int(length) else 1)):
            self.sim.later(second, lambda second=second: step(second))
        self.sim.later(max(length, 0.05), lambda: step(length))

    def obey(self, cluster, header, name, a):
        if cluster == 6:
            on = {"on": 1, "off": 0, "toggle": 1 - self.value(6, 0)}[name]
            self.moving += 1
            self.put(6, 0, on)
            self.tell(0.05, 6, 0)
        elif name in ("move_to_level", "move_to_level_with_on_off"):
            if a.level and name.endswith("on_off") and not self.value(6, 0):
                self.put(6, 0, 1)
                self.tell(0.05, 6, 0)
            self.move_level(a.level, a.transition_time or 0)
        elif name == "move_to_color_temp":
            self.put(0x300, 7, a.color_temp_mireds)
            self.put(0x300, 8, 2)
            self.put(0x300, 0x4001, 2)
        elif name == "move_to_color":
            self.put(0x300, 3, a.color_x)
            self.put(0x300, 4, a.color_y)
            self.put(0x300, 8, 1)
            self.put(0x300, 0x4001, 1)
        elif name == "color_loop_set":
            if a.action:
                self.put(0x300, 0x4002, 1)
            elif a.update_flags & 1:
                self.put(0x300, 0x4002, 0)
        return super().obey(cluster, header, name, a)


class Remote(Device):
    """The four-button remote (Styrbar), with the messages its firmware sends."""

    def __init__(self, sim):
        super().__init__(sim, "remote", REMOTE, 0x1847, True, {
            (0, 4): [0x42, "IKEA of Sweden"], (0, 5): [0x42, "Remote Control N2"],
            (0, 0x4000): [0x42, "1.0.024"], (1, 0x20): [0x20, 25], (1, 0x21): [0x20, 90],
            (0x20, 0): [0x23, 13200], (0x20, 1): [0x23, 24], (0x20, 2): [0x21, 40],
            (6, 0): [0x10, 0],
        })

    def command(self, cluster, command, payload=b"", maker=None, quiet=False):
        self.zcl(cluster, command, payload, server=False, maker=maker, quiet=quiet)

    def press(self, button, long=False, held=0.6, late=False):
        """Press a button, or hold it for `held` seconds. `late` delays the stray "on" of the
        arrows, which the firmware sends as a hold begins."""
        after = self.sim.later
        if button in ("on", "off"):
            up = button == "on"
            if not long:
                return self.command(6, 1 if up else 0)
            self.command(8, 0x05 if up else 0x01, bytes([0 if up else 1, 83]))
            return after(held, lambda: self.command(8, 0x07 if up else 0x03))
        side = 1 if button == "left" else 0
        if not long:
            return self.command(5, 0x07, bytes([side, 1, 13, 0]), IKEA)
        self.command(5, 0x09, bytes([0, 0]), IKEA)
        after(0.9 if late else 0.3, lambda: self.command(6, 1))
        begin = 1.1 if late else 0.5
        after(begin, lambda: self.command(5, 0x08, bytes([side, 13, 0]), IKEA))
        milliseconds = int(held * 1000)
        after(begin + held, lambda: self.command(
            5, 0x09, milliseconds.to_bytes(2, "little"), IKEA))
        return None

    def check_in(self):
        self.zcl(0x20, 0x00, quiet=True)

    def ask_firmware(self, version=65572):
        body = b"\x00" + (IKEA).to_bytes(2, "little") + b"\x02\x11" + version.to_bytes(4, "little")
        self.command(0x19, 0x01, body)


class Simulator:
    def __init__(self, link, version=13, network=True):
        self.link, self.version, self.network = link, version, network
        self.commands = COMMANDS[version]
        self.names = {spec[0]: name for name, spec in self.commands.items()}
        self.bulb, self.remote = Bulb(self), Remote(self)
        self.devices = [self.bulb, self.remote]
        self.lock = threading.RLock()
        self.jobs, self.order = [], itertools.count()
        self.asked = []  # every EZSP command: (time, name, arguments)
        self.sent = []  # every message to a device or to all: dictionaries
        self.forbidden = []
        self.line = {"naks": 0, "resent": 0, "resets": 0, "bad": 0}
        self.config, self.values, self.multicast = {}, {}, {}
        self.mute = False  # a dongle that no longer answers
        self.running, self.master, self.slave = False, None, None
        self.wake_read, self.wake_write = os.pipe()
        self.clear_line()

    # Life

    def start(self):
        self.running = True
        self.plug()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()
        return self

    def stop(self):
        self.running = False
        os.write(self.wake_write, b"x")
        self.thread.join()
        self.unplug()

    def plug(self):
        with self.lock:
            if self.master is not None:
                return
            self.master, self.slave = pty.openpty()
            tty.setraw(self.slave)
            os.set_blocking(self.master, False)
            temporary = self.link + ".new"
            os.symlink(os.ttyname(self.slave), temporary)
            os.replace(temporary, self.link)
            self.clear_line()
            self.joined = False
        os.write(self.wake_write, b"x")

    def unplug(self):
        with self.lock:
            if self.master is None:
                return
            os.unlink(self.link)
            os.close(self.slave)
            os.close(self.master)
            self.master = self.slave = None

    def later(self, delay, job):
        with self.lock:
            heapq.heappush(self.jobs, (time.monotonic() + delay, next(self.order), job))
        os.write(self.wake_write, b"x")

    def do(self, job):
        """Run a job in the thread of the simulator, and wait for it."""
        done = threading.Event()
        self.later(0, lambda: (job(), done.set()))
        done.wait(5)

    def run(self):
        while self.running:
            with self.lock:
                now = time.monotonic()
                wait = max(0, self.jobs[0][0] - now) if self.jobs else 1
                watched = [self.wake_read] + ([self.master] if self.master is not None else [])
            try:
                ready, _, _ = select.select(watched, [], [], min(wait, 0.2))
            except (OSError, ValueError):
                continue
            if self.wake_read in ready:
                os.read(self.wake_read, 4096)
            with self.lock:
                if self.master is not None and self.master in ready:
                    try:
                        self.received(os.read(self.master, 4096))
                    except OSError:
                        time.sleep(0.02)
                while self.jobs and self.jobs[0][0] <= time.monotonic():
                    heapq.heappop(self.jobs)[2]()
                self.resend()

    # The serial line (ASH), from the side of the dongle

    def clear_line(self):
        self.buffer = bytearray()
        self.next_send = self.next_receive = 0
        self.waiting = []  # frames not yet acknowledged: [number, payload, time sent]
        self.connected = False
        self.rejecting = False
        self.corrupted = 0  # how many of the next data frames to damage

    def received(self, data):
        if self.mute:
            return
        for byte in data:
            if byte == ash.Reserved.CANCEL:
                self.buffer.clear()
            elif byte == ash.Reserved.FLAG:
                raw, self.buffer = bytes(self.buffer), bytearray()
                if raw:
                    self.frame(raw)
            elif byte not in (ash.Reserved.XON, ash.Reserved.XOFF):
                self.buffer.append(byte)

    def frame(self, raw):
        try:
            frame = ash.parse_frame(ash.AshProtocol._unstuff_bytes(raw))
        except ash.ParsingError:
            self.line["bad"] += 1
            return self.reject()
        if isinstance(frame, ash.RstFrame):
            self.line["resets"] += 1
            self.clear_line()
            self.joined = False
            self.connected = True
            self.later(0.05, lambda: self.write(
                ash.RStackFrame(version=2, reset_code=t.NcpResetCode.RESET_SOFTWARE)))
            return None
        if not self.connected:
            return None
        self.acknowledged(frame.ack_num)
        if isinstance(frame, ash.NakFrame):
            self.line["naks"] += 1
            for entry in self.waiting:
                self.write_data(entry, again=True)
        elif isinstance(frame, ash.DataFrame):
            if frame.frm_num != self.next_receive:
                if frame.re_tx:
                    return self.write(ash.AckFrame(res=0, ncp_ready=0, ack_num=self.next_receive))
                return self.reject()
            self.rejecting = False
            self.next_receive = (self.next_receive + 1) % 8
            self.write(ash.AckFrame(res=0, ncp_ready=0, ack_num=self.next_receive))
            self.command(frame.ezsp_frame)
        return None

    def reject(self):
        if self.connected and not self.rejecting:
            self.rejecting = True
            self.write(ash.NakFrame(res=0, ncp_ready=0, ack_num=self.next_receive))

    def acknowledged(self, number):
        while self.waiting and self.waiting[0][0] != number:
            if (number - self.waiting[0][0]) % 8 > len(self.waiting):
                break
            self.waiting.pop(0)

    def write(self, frame, damage=False):
        if self.master is None or self.mute:
            return
        raw = bytearray(frame.to_bytes())
        if damage:
            raw[len(raw) // 2] ^= 0x04
        try:
            os.write(self.master, ash.AshProtocol._stuff_bytes(raw) + bytes([ash.Reserved.FLAG]))
        except OSError:
            pass

    def write_data(self, entry, again=False):
        entry[2] = time.monotonic()
        if again:
            self.line["resent"] += 1
        damage = self.corrupted > 0
        self.corrupted -= damage
        self.write(ash.DataFrame(frm_num=entry[0], re_tx=again, ack_num=self.next_receive,
                                 ezsp_frame=entry[1]), damage)

    def resend(self):
        for entry in self.waiting:
            if time.monotonic() - entry[2] > 1.6:
                self.write_data(entry, again=True)

    def push(self, payload):
        if not self.connected or self.master is None:
            return
        entry = [self.next_send, payload, 0]
        self.next_send = (self.next_send + 1) % 8
        self.waiting.append(entry)
        self.write_data(entry)

    # EZSP

    def command(self, data):
        if data[1:3] == b"\x00\x00" and len(data) == 4:
            # The first question comes in the old format, before the versions are known.
            self.asked.append((time.monotonic(), "version", {"desiredProtocolVersion": data[3]}))
            kind = self.commands["version"][2]
            answer = t.serialize_dict((), {"protocolVersion": self.version, "stackType": 2,
                                           "stackVersion": 0x7440}, kind)
            return self.push(bytes([data[0], 0x80, 0x00]) + answer)
        sequence, number = data[0], int.from_bytes(data[3:5], "little")
        name = self.names[number]
        schema = self.commands[name][1]
        if isinstance(schema, dict):
            arguments, rest = t.deserialize_dict(data[5:], schema)
        else:
            parsed, rest = schema.deserialize(data[5:])
            arguments = parsed.as_dict()
        assert not rest, (name, data.hex())
        self.asked.append((time.monotonic(), name, arguments))
        if name in FORBIDDEN:
            self.forbidden.append(name)
        handler = getattr(self, f"on_{name}", None)
        values = handler(**arguments) if handler else {}
        if values is None:
            values, name = {"status": t.EzspStatus.ERROR_INVALID_FRAME_ID if self.version < 14 else 0x0C}, "invalidCommand"
        return self.push(self.encode(sequence, 0x80, name, values))

    def encode(self, sequence, control, name, values):
        number, _, schema = self.commands[name]
        head = bytes([sequence, control, 0x01]) + number.to_bytes(2, "little")
        if not isinstance(schema, dict):
            fields = {field.name: field.type for field in schema.fields}
            return head + schema(**{n: values.get(n, empty(k)) for n, k in fields.items()
                                    }).serialize()
        return head + b"".join(
            (kind(values[field]) if field in values and not isinstance(values[field], kind)
             else values.get(field, empty(kind))).serialize()
            for field, kind in schema.items())

    def callback(self, name, **values):
        self.push(self.encode(0xFF, 0x90, name, values))

    def status(self, good=True, bad=0x66, sl_bad=0x0C01):
        if good:
            return 0
        return bad if self.version < 14 else sl_bad

    def on_version(self, desiredProtocolVersion):
        return {"protocolVersion": self.version, "stackType": 2, "stackVersion": 0x7440}

    def on_customFrame(self, **_):
        return None

    def on_getConfigurationValue(self, configId):
        return {"value": self.config.get(int(configId), 0)}

    def on_setConfigurationValue(self, configId, value):
        self.config[int(configId)] = value
        return {}

    def on_getValue(self, valueId):
        if valueId == t.EzspValueId.VALUE_VERSION_INFO:
            return {"value": b"\x00\x00\x07\x04\x04\x00\xaa"}
        return {"value": self.values.get(int(valueId), b"\x00")}

    def on_setValue(self, valueId, value):
        self.values[int(valueId)] = bytes(value)
        return {}

    def on_networkState(self):
        return {"status": t.EmberNetworkStatus.JOINED_NETWORK if self.joined
                else t.EmberNetworkStatus.NO_NETWORK}

    def on_networkInit(self, **_):
        if not self.network:
            return {"status": self.status(False, 0x93, 0x17)}
        self.joined = True
        up = 0x90 if self.version < 14 else 0x15
        self.later(0.05, lambda: self.callback("stackStatusHandler", status=up))
        return {}

    def on_getNetworkParameters(self):
        kind = t.EmberNetworkParameters
        return {
            "nodeType": t.EmberNodeType.COORDINATOR,
            "parameters": kind(
                extendedPanId=t.ExtendedPanId.convert("84:22:d7:00:00:00:00:04"),
                panId=t.EmberPanId(0xFC10), radioTxPower=t.uint8_t(8), radioChannel=t.uint8_t(20),
                joinMethod=t.EmberJoinMethod(0), nwkManagerId=t.EmberNodeId(0),
                nwkUpdateId=t.uint8_t(0), channels=t.Channels.ALL_CHANNELS),
        }

    def on_getEui64(self):
        return {"eui64": COORDINATOR}

    def on_getChildData(self, index):
        return {"status": self.status(False, 0x01, 0x01)}

    def on_getMfgToken(self, tokenId):
        return {"tokenData": b"\xff" * 8}

    def on_getTokenData(self, **_):
        return {"status": 0x01}

    def on_getCurrentSecurityState(self):
        return {"state": t.EmberCurrentSecurityState(
            bitmask=t.EmberCurrentSecurityBitmask.TRUST_CENTER_USES_HASHED_LINK_KEY,
            trustCenterLongAddress=COORDINATOR)}

    def on_getNetworkKeyInfo(self):
        return {"network_key_info": t.SecurityManagerNetworkKeyInfo(
            network_key_set=t.Bool.true, alternate_network_key_set=t.Bool.false,
            network_key_sequence_number=t.uint8_t(0), alt_network_key_sequence_number=t.uint8_t(0),
            network_key_frame_counter=t.uint32_t(2969603))}

    def on_getMulticastTableEntry(self, index):
        entry = self.multicast.get(index)
        return {"value": entry} if entry else {}

    def on_setMulticastTableEntry(self, index, value):
        self.multicast[index] = value
        return {}

    def on_readCounters(self):
        return {"values": [t.uint16_t(0)] * 41}

    def on_lookupNodeIdByEui64(self, eui64):
        nwk = next((d.nwk for d in self.devices if d.ieee == eui64), 0xFFFF)
        return {"nodeId": nwk, "nwk": nwk}

    def on_lookupEui64ByNodeId(self, nodeId):
        ieee = next((d.ieee for d in self.devices if d.nwk == nodeId), None)
        return {"eui64": ieee} if ieee else {"status": self.status(False, 0x01, 0x01)}

    def on_sendUnicast(self, **a):
        nwk = int(a.get("indexOrDestination", a.get("nwk", 0)))
        aps = a.get("apsFrame") or a["aps_frame"]
        tag = a.get("messageTag", a.get("message_tag"))
        data = bytes(a.get("messageContents", a.get("message")))
        device = next((d for d in self.devices if d.nwk == nwk), None)
        self.note("unicast", nwk, aps, data)
        reached = device is not None and device.reachable and not device.unreliable
        if device is not None and device.unreliable:
            device.unreliable -= 1

        def told():
            status = self.status(reached)
            self.callback("messageSentHandler", type=0, message_type=0, indexOrDestination=nwk,
                          nwk=nwk, apsFrame=aps, aps_frame=aps, messageTag=tag, message_tag=tag,
                          status=status)
            if reached:
                self.later(0.01, lambda: device.heard(aps, data))

        self.later(0.01 if reached else 0.2, told)
        return {"sequence": aps.sequence}

    def on_sendBroadcast(self, **a):
        aps = a.get("apsFrame") or a["aps_frame"]
        data = bytes(a.get("messageContents", a.get("message")))
        self.note("broadcast", int(a["destination"]), aps, data)
        if aps.clusterId in (zdo_t.ZDOCmd.IEEE_addr_req, zdo_t.ZDOCmd.NWK_addr_req):
            wanted = data[1:3] if aps.clusterId == zdo_t.ZDOCmd.IEEE_addr_req else data[1:9]
            for device in self.devices:
                if wanted in (zt.NWK(device.nwk).serialize(), device.ieee.serialize()):
                    self.later(0.05, lambda device=device: device.heard(aps, data))
        return {"sequence": aps.sequence}

    def note(self, kind, nwk, aps, data):
        self.sent.append({
            "time": time.monotonic(), "kind": kind, "to": nwk, "profile": int(aps.profileId),
            "cluster": int(aps.clusterId), "from": int(aps.sourceEndpoint),
            "endpoint": int(aps.destinationEndpoint), "options": int(aps.options),
            "sequence": int(aps.sequence), "data": data.hex(),
        })

    def incoming(self, device, profile, cluster, source, target, data, broadcast):
        aps = t.EmberApsFrame(
            profileId=t.uint16_t(profile), clusterId=t.uint16_t(cluster),
            sourceEndpoint=t.uint8_t(source), destinationEndpoint=t.uint8_t(target),
            options=t.EmberApsOption(0x0100), groupId=t.uint16_t(0),
            sequence=t.uint8_t(device.next_sequence()))
        kind = 4 if broadcast else 0
        assert kind != 4 or t.EmberIncomingMessageType(4).name == "INCOMING_BROADCAST"
        self.callback(
            "incomingMessageHandler", type=kind, message_type=kind, apsFrame=aps, aps_frame=aps,
            lastHopLqi=200, lqi=200, lastHopRssi=-50, rssi=-50, sender=device.nwk, nwk=device.nwk,
            eui64=device.ieee, bindingIndex=255, binding_index=255, addressIndex=255,
            address_index=255, messageContents=data, message=data)

    # What a test asks of the devices

    def device(self, name):
        return self.bulb if name == "bulb" else self.remote

    def silent(self, name):
        self.device(name).reachable = False

    def back(self, name):
        self.device(name).reachable = True

    def corrupt(self, count=1):
        self.corrupted = count

    def join(self, name, nwk=None):
        """The device leaves the network and comes back, maybe with another short address."""
        device = self.device(name)
        device.nwk = nwk or device.nwk
        self.callback("trustCenterJoinHandler", newNodeId=device.nwk, nwk=device.nwk,
                      newNodeEui64=device.ieee, ieee=device.ieee,
                      status=t.EmberDeviceUpdate.STANDARD_SECURITY_SECURED_REJOIN,
                      device_update_status=t.EmberDeviceUpdate.STANDARD_SECURITY_SECURED_REJOIN,
                      policyDecision=t.EmberJoinDecision.NO_ACTION, parentOfNewNodeId=0,
                      parent_nwk=0)
        self.later(0.1, device.announce)

    def leave(self, name):
        device = self.device(name)
        self.callback("trustCenterJoinHandler", newNodeId=device.nwk, newNodeEui64=device.ieee,
                      status=t.EmberDeviceUpdate.DEVICE_LEFT,
                      policyDecision=t.EmberJoinDecision.NO_ACTION, parentOfNewNodeId=0)


def main():
    simulator = Simulator(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 13).start()
    print("ready on", sys.argv[1], flush=True)
    for line in sys.stdin:
        words = line.split()
        if not words:
            continue
        verb, rest = words[0], words[1:]
        if verb == "press":
            simulator.do(lambda: simulator.remote.press(rest[0], "long" in rest))
        elif verb == "announce":
            simulator.do(simulator.device(rest[0]).announce)
        elif verb == "sent":
            for message in simulator.sent:
                print(message)
        elif verb in ("silent", "back", "join", "leave", "corrupt", "plug", "unplug"):
            simulator.do(lambda: getattr(simulator, verb)(*rest))
        else:
            print("unknown command", verb)
    simulator.stop()


if __name__ == "__main__":
    main()
