"""A fake Midea air conditioner (type 0xAC, protocol V3), for tests. It never leaves 127.0.0.1.

It uses the original library: its encryption, its packets, and its StateSet class, which must build again exactly
the frame that was received, or the frame is counted as wrong.

    midea_sim.py PORT [--b5]     prints its token and its key, then takes lines on its input:
        set {"mode": 4, ...}     the remote control changes something; the device says so by itself
        drop                     hangs up
        off / on                 stops answering at all, and comes back
        state                    prints what it holds and the settings it was sent
"""
import asyncio, json, os, sys
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path.home() / ".cache/lava/ha/mideapkg"))
from Crypto.Util.strxor import strxor
from midealan.crc8 import calculate
from midealan.devices.ac.message import StateSet
from midealan.packet_builder import PacketBuilder
from midealan.security import LocalSecurity

START = dict(power=False, mode=2, target_temperature=24.0, fan_speed=102, swing_vertical=False, swing_horizontal=False, boost_mode=False, power_saving=False,
             smart_eye=False, dry=False, aux_heating=False, independent_ptc=False, follow_me=False, eco_mode=False, temp_fahrenheit=False, sleep_mode=False,
             natural_wind=False, frost_protect=False, comfort_mode=False, anion=False, power_on_timer=0, power_off_timer=0, indoor=21.5, compressor=0, defrosting=False)
FLAGS = dict(swing_vertical=(7, 0x0C), swing_horizontal=(7, 0x03), boost_mode=(8, 0x20), power_saving=(8, 0x08), follow_me=(8, 0x80), smart_eye=(9, 0x01), dry=(9, 0x04),
             aux_heating=(9, 0x08), eco_mode=(9, 0x80), anion=(9, 0x20), temp_fahrenheit=(10, 0x04), sleep_mode=(10, 0x01), natural_wind=(17, 0x40), frost_protect=(21, 0x80),
             comfort_mode=(22, 0x01), independent_ptc=(22, 0x08))
# What a device that can do little says of itself: it cools, dries and has "auto", but does not heat; swings vertically; low, high and auto; eco, no boost; 17 to 30 degrees.
SKILLS = {0x0214: [0], 0x0215: [0], 0x0210: [4], 0x0212: [1], 0x021A: [2], 0x0225: [34, 60, 34, 60, 34, 60, 0]}


def slot(minutes):
    return (0x7F, 15) if minutes <= 0 else (0x80 | minutes // 15, 15 - minutes % 15)


def minutes(byte, less):
    return (byte & 0x7F) * 15 + 15 - less if byte & 0x80 else 0


def framed(kind, body):
    frame = bytearray([0xAA, 10 + len(body), 0xAC, 0, 0, 0, 0, 0, 3, kind]) + bytearray(body)
    frame.append(-sum(frame[1:]) & 0xFF)
    return bytes(frame)


def read_set(frame):
    """The settings of a set frame, and what is wrong with it."""
    b = frame[10:-1]
    s = {name: bool(b[at] & mask) for name, (at, mask) in FLAGS.items()}
    target = (b[2] & 0x0F) + 16 + (0.5 if b[2] & 0x10 else 0)
    if b[18]:
        target = (b[18] & 0x1F) + 12 + (0.5 if b[2] & 0x10 else 0)
    s.update(power=bool(b[1] & 1), mode=b[2] >> 5, target_temperature=target, fan_speed=b[3] & 0x7F, power_on_timer=0, power_off_timer=0)
    if b[3] & 0x80:
        s.update(power_on_timer=minutes(b[4], b[6] >> 4), power_off_timer=minutes(b[5], b[6] & 15))
    again = StateSet(frame[8])
    for name, value in s.items():
        setattr(again, name, value)
    if not b[3] & 0x80:
        again.power_on_timer = again.power_off_timer = None
    wrong = []
    if bytes(again.serialize())[10:-3] != frame[10:-3]:
        wrong.append("the library would not build this frame: " + frame.hex())
    if calculate(b[:-1]) != b[-1] or not 1 <= b[-2] <= 253:
        wrong.append("bad number or CRC")
    if sum(frame[1:]) & 0xFF or frame[1] != len(frame) - 1:
        wrong.append("bad checksum or size")
    return s, wrong


class Sim:
    def __init__(self, port, b5=False, **start):
        self.port, self.b5 = port, b5
        self.token, self.key, self.device = os.urandom(64), os.urandom(32), int.from_bytes(os.urandom(6), "big") % 10**15 + 10**14
        self.state = {**START, **start}
        self.sets, self.asked, self.wrong, self.lines, self.beats, self.meetings = [], [], [], set(), 0, 0
        self.silent, self.lazy, self.mute_skills = False, False, False
        self.server = None

    async def start(self):
        self.server = await asyncio.start_server(self.serve, "127.0.0.1", self.port)

    async def stop(self):
        """Unplugged: the port is closed, and so is every connection."""
        self.server.close()
        self.drop()

    def drop(self):
        for w, _ in list(self.lines):
            w.transport.abort()

    # ---- what it sends ----

    def c0(self, kind):
        s, b = self.state, bytearray(26)
        b[0], b[1], t = 0xC0, int(s["power"]), s["target_temperature"]
        half = 0x10 if t % 1 else 0
        # Under 17 degrees, the true value is in another byte.
        b[2] = s["mode"] << 5 | half | (int(t) + (1 if t < 17 else 0) - 16)
        b[13] = 4 if t < 17 else 0
        on, on_less = slot(s["power_on_timer"])
        off, off_less = slot(s["power_off_timer"])
        b[3], b[4], b[5], b[6] = s["fan_speed"], on, off, on_less << 4 | off_less
        b[7] = 0x30 | (0x0C if s["swing_vertical"] else 0) | (3 if s["swing_horizontal"] else 0)
        b[8] = (0x20 if s["boost_mode"] else 0) | (8 if s["power_saving"] else 0) | (0x40 if s["independent_ptc"] else 0) | (0x80 if s["follow_me"] else 0)
        b[9] = (2 if s["natural_wind"] else 0) | (4 if s["dry"] else 0) | (0x10 if s["eco_mode"] else 0) | (8 if s["aux_heating"] else 0) | (0x20 if s["anion"] else 0)
        b[10] = (4 if s["temp_fahrenheit"] else 0) | (1 if s["sleep_mode"] else 0) | (2 if s["boost_mode"] else 0)
        whole = int(s["indoor"])
        b[11], b[12], b[15] = whole * 2 + 50, 0xFF, round(abs(s["indoor"] - whole) * 10)
        b[21], b[22] = 0x80 if s["frost_protect"] else 0, int(s["comfort_mode"])
        return framed(kind, b + bytes([calculate(b)]))

    def a0(self):
        s, b = self.state, bytearray(26)
        t = s["target_temperature"]
        b[0], b[1] = 0xA0, int(s["power"]) | (int(t) - 12) << 1 | (0x40 if t % 1 else 0)
        b[2], b[3] = s["mode"] << 5, s["fan_speed"]
        b[7] = (0x0C if s["swing_vertical"] else 0) | (3 if s["swing_horizontal"] else 0)
        b[8] = (0x20 if s["boost_mode"] else 0) | (8 if s["power_saving"] else 0)
        b[9] = (1 if s["smart_eye"] else 0) | (4 if s["dry"] else 0) | (8 if s["aux_heating"] else 0) | (0x10 if s["eco_mode"] else 0) | (0x20 if s["anion"] else 0)
        b[10] = (1 if s["sleep_mode"] else 0) | (2 if s["boost_mode"] else 0) | (0x40 if s["natural_wind"] else 0)
        b[11], b[14], b[21] = 8 if s["independent_ptc"] else 0, int(s["comfort_mode"]), 0x80 if s["frost_protect"] else 0
        return framed(5, b + bytes([calculate(b)]))

    def group(self, n):
        b = bytearray(24)
        b[0], b[1], b[2], b[3] = 0xC1, 0x21, 0x01, 0x40 | n
        if n == 1:
            b[4] = self.state["compressor"]
        if n == 5:
            b[10] = int(self.state["defrosting"])
        return framed(3, b + bytes([calculate(b)]))

    def skills(self, more):
        """In two parts: the first says that there is a second one. A device that says nothing of itself sends an empty list."""
        half = list(SKILLS.items())[3:] if more else list(SKILLS.items())[:3]
        half = half if self.b5 else []
        b = bytearray([0xB5, len(half)])
        for tag, value in half:
            b += tag.to_bytes(2, "little") + bytes([len(value)]) + bytes(value)
        b += bytes([0 if more or not self.b5 else 1, 0])
        return framed(3, b + bytes([calculate(b)]))

    def answer(self, frame):
        if frame[9] == 0xA0:
            return framed(0xA0, bytes(20))
        b = frame[10:-1]
        if frame[9] == 2 and b[0] == 0x40:
            settings, wrong = read_set(frame)
            self.sets.append(frame)
            self.wrong += wrong
            self.state.update(settings)
            return None if self.lazy else self.c0(2)
        if frame[9] == 3 and b[0] == 0x41:
            self.asked.append(b[:4].hex())
            if b[1] == 0x81:
                return self.c0(3)
            return self.group(b[3] & 0x0F)
        if frame[9] == 3 and b[0] == 0xB5:
            self.asked.append(b[:-2].hex())
            return None if self.mute_skills else self.skills(len(b) > 5)
        if frame[9] == 3 and b[0] == 0xB1:
            return framed(3, bytes([0xB1, 0]) + bytes([calculate(bytes([0xB1, 0]))]))
        return None

    def push(self, change=None, frame=None, noise=None):
        """The remote control was used: tells it to whoever is connected."""
        self.state.update(change or {})
        for w, line in list(self.lines):
            w.write(noise if noise is not None else line(frame or self.a0()))

    # ---- the connection ----

    async def serve(self, reader, writer):
        security = LocalSecurity()
        count = 0

        def wrap(data):
            nonlocal count
            fill = -(len(data) + 2) % 16
            header = bytes([0x83, 0x70]) + (len(data) + fill + 32).to_bytes(2, "big") + bytes([0x20, fill << 4 | 3])
            plain = count.to_bytes(2, "big") + data + os.urandom(fill)
            count += 1
            return header + security.aes_cbc_encrypt(plain, session) + sha256(header + plain).digest()

        def line(frame):
            return wrap(PacketBuilder(self.device, frame).finalize())

        me = None
        try:
            hello = await reader.readexactly(72)
            if hello != bytes([0x83, 0x70, 0, 64, 0x20, 0, 0, 0]) + self.token:
                writer.write(bytes([0x83, 0x70, 0, 5, 0x20, 0x0F, 0, 0]) + b"ERROR")
                return
            self.meetings += 1
            plain = os.urandom(32)
            session = strxor(plain, self.key)
            writer.write(bytes([0x83, 0x70, 0, 64, 0x20, 1, 0, 0]) + security.aes_cbc_encrypt(plain, self.key) + sha256(plain).digest())
            me = (writer, line)
            self.lines.add(me)
            heard = -1
            while True:
                head = await reader.readexactly(6)
                rest = await reader.readexactly(int.from_bytes(head[2:4], "big") + 2)
                plain = security.aes_cbc_decrypt(rest[:-32], session)
                heard += 1
                if head[:2] != b"\x83\x70" or head[5] & 15 != 6 or sha256(head + plain).digest() != rest[-32:] or int.from_bytes(plain[:2], "big") != heard:
                    self.wrong.append("bad encrypted frame: " + (head + plain).hex())
                    return
                packet = plain[2:len(plain) - (head[5] >> 4)]
                if packet[-16:] != security.encode32_data(packet[:-16]) or int.from_bytes(packet[4:6], "little") != len(packet) or int.from_bytes(packet[20:28], "little") != self.device:
                    self.wrong.append("bad packet: " + packet.hex())
                if self.silent:
                    continue
                if packet[3] == 0x10:
                    self.beats += 1
                    writer.write(wrap(PacketBuilder(self.device, b"").finalize(0)))
                    continue
                back = self.answer(security.aes_decrypt(packet[40:-16]))
                if back:
                    writer.write(line(back))
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self.lines.discard(me)
            writer.close()


async def main():
    sim = Sim(int(sys.argv[1]), "--b5" in sys.argv)
    await sim.start()
    print(json.dumps({"device": sim.device, "token": sim.token.hex(), "key": sim.key.hex()}), flush=True)
    while said := (await asyncio.to_thread(sys.stdin.readline)).strip():
        word, _, rest = said.partition(" ")
        if word == "set":
            sim.push(json.loads(rest))
        elif word == "drop":
            sim.drop()
        elif word == "off":
            await sim.stop()
        elif word == "on":
            await sim.start()
        elif word == "state":
            print(json.dumps({**sim.state, "sets": [f.hex() for f in sim.sets], "wrong": sim.wrong}), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
