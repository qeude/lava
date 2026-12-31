// Virtual Matter devices for matter_test.mjs. It runs inside the matterjs-server image, which ships matter.js:
// STORAGE_PATH=folder node ref/matter_devices.mjs
// On port 5599: GET / gives the pairing codes and every state, POST / runs [device, endpoint, cluster, values]
// or [device, endpoint, "press", times].
import http from 'node:http';
import { ServerNode, Endpoint, VendorId } from '@matter/main';
import * as all from '@matter/main/behaviors';
import * as D from '@matter/main/devices';
import * as E from '@matter/main/endpoints';
const { AggregatorEndpoint } = E;
const nodes = {};
let number = 0;
async function node(id, name, label, ends, root = {}) {
  number++;
  const n = await ServerNode.create(ServerNode.RootEndpoint, {
    id, network: { port: 5700 + number },
    commissioning: { passcode: 20202020 + number, discriminator: 256 * number + 7 },
    productDescription: { name, deviceType: 256 },
    basicInformation: { vendorName: 'Lab', vendorId: VendorId(0xfff1), productName: name, productLabel: name, productId: 0x8000 + number, nodeLabel: label, serialNumber: 'SN-' + id, uniqueId: 'u-' + id, hardwareVersion: 1, hardwareVersionString: '1.0', softwareVersion: 2, softwareVersionString: '2.1' },
    ...root,
  });
  nodes[id] = { n, ends: {} };
  for (const [key, make, inside] of ends) {
    const e = make(); await n.add(e); nodes[id].ends[key] = e;
    for (const [k, m] of inside ?? []) { const c = m(); await e.add(c); nodes[id].ends[k] = c; }
  }
  await n.start();
}
const at = (type, id, state = {}) => () => new Endpoint(type, { id, ...state });
const color = { colorMode: 0, enhancedColorMode: 0, currentHue: 100, currentSaturation: 200, colorTempPhysicalMinMireds: 153, colorTempPhysicalMaxMireds: 500, coupleColorTempToLevelMinMireds: 153, startUpColorTemperatureMireds: null, colorTemperatureMireds: 250 };
const white = { colorMode: 2, enhancedColorMode: 2, colorTempPhysicalMinMireds: 153, colorTempPhysicalMaxMireds: 454, coupleColorTempToLevelMinMireds: 153, startUpColorTemperatureMireds: null, colorTemperatureMireds: 300 };
const level = { currentLevel: 128, minLevel: 1, maxLevel: 254 };

await node('color', 'Color Lamp', '', [['1', at(D.ExtendedColorLightDevice.with(all.ColorControlServer.with('HueSaturation', 'Xy', 'ColorTemperature')), 'l', { onOff: { onOff: false }, levelControl: level, colorControl: color })]]);
await node('white', 'White Lamp', 'Lampe bureau', [['1', at(D.ColorTemperatureLightDevice, 'l', { onOff: { onOff: true }, levelControl: level, colorControl: white })]]);
await node('dim', 'Dim Lamp', '', [['1', at(D.DimmableLightDevice, 'l', { onOff: { onOff: false }, levelControl: level })]]);
await node('onoff', 'Simple Lamp', '', [['1', at(D.OnOffLightDevice, 'l', { onOff: { onOff: false } })]]);
const range = { rangeMin: 0, rangeMax: 1e9, percentMax: 100 };
const accuracy = (measurementType, max) => ({ measurementType, measured: true, minMeasuredValue: -max, maxMeasuredValue: max, accuracyRanges: [{ ...range, rangeMin: -max, rangeMax: max }] });
await node('plug', 'Power Plug', 'Prise', [
  ['1', at(D.OnOffPlugInUnitDevice, 'p', { onOff: { onOff: true } })],
  ['2', at(E.ElectricalSensorEndpoint.with(all.PowerTopologyServer.with('NodeTopology'), all.ElectricalPowerMeasurementServer.with('AlternatingCurrent').enable({ attributes: { voltage: true, activeCurrent: true, frequency: true, rmsVoltage: true, rmsCurrent: true, powerFactor: true } }), all.ElectricalEnergyMeasurementServer.with('ImportedEnergy', 'CumulativeEnergy')), 's', {
    electricalPowerMeasurement: { powerMode: 2, numberOfMeasurementTypes: 3, accuracy: [accuracy(5, 1e7), accuracy(1, 3e5), accuracy(2, 2e4)], activePower: 42500, voltage: 231200, activeCurrent: 184, frequency: 50000, rmsVoltage: 231000, rmsCurrent: 183, powerFactor: 9800 },
    electricalEnergyMeasurement: { accuracy: accuracy(14, 1e12), cumulativeEnergyImported: { energy: 12345678 } } })]]);
await node('sensors', 'Sensor Box', '', [
  ['1', at(D.TemperatureSensorDevice, 't', { temperatureMeasurement: { measuredValue: 2137, minMeasuredValue: -4000, maxMeasuredValue: 12500 } })],
  ['2', at(D.HumiditySensorDevice, 'h', { relativeHumidityMeasurement: { measuredValue: 4512, minMeasuredValue: 0, maxMeasuredValue: 10000 } })],
  ['3', at(D.PressureSensorDevice, 'p', { pressureMeasurement: { measuredValue: 1013, minMeasuredValue: 300, maxMeasuredValue: 1100 } })],
  ['4', at(D.LightSensorDevice, 'l', { illuminanceMeasurement: { measuredValue: 20001, minMeasuredValue: 1, maxMeasuredValue: 65533 } })],
  ['5', at(D.OccupancySensorDevice.with(all.OccupancySensingServer.with('PassiveInfrared')), 'o', { occupancySensing: { occupancy: { occupied: false }, occupancySensorType: 0, occupancySensorTypeBitmap: { pir: true } } })],
  ['6', at(D.ContactSensorDevice.with(all.PowerSourceServer.with('Battery', 'Replaceable')), 'c', { booleanState: { stateValue: true }, powerSource: { status: 1, order: 1, description: 'Battery', batPercentRemaining: 170, batVoltage: 2950, batChargeLevel: 0, batReplacementNeeded: false, batReplaceability: 2, batReplacementDescription: 'CR2032', batQuantity: 1 } })],
  ['7', at(D.WaterLeakDetectorDevice, 'w', { booleanState: { stateValue: false } })],
  ['8', at(D.SmokeCoAlarmDevice.with(all.SmokeCoAlarmServer.with('SmokeAlarm', 'CoAlarm')), 's', { smokeCoAlarm: { expressedState: 0, smokeState: 0, coState: 0, batteryAlert: 0, testInProgress: false, hardwareFaultAlert: false, endOfServiceAlert: 0 } })],
  ['9', at(D.AirQualitySensorDevice.with(all.AirQualityServer.with('Fair', 'Moderate', 'VeryPoor', 'ExtremelyPoor'), all.CarbonDioxideConcentrationMeasurementServer.with('NumericMeasurement'), all.Pm25ConcentrationMeasurementServer.with('NumericMeasurement')), 'a', { airQuality: { airQuality: 2 }, carbonDioxideConcentrationMeasurement: { measuredValue: 612, minMeasuredValue: 0, maxMeasuredValue: 5000, measurementUnit: 0, measurementMedium: 0 }, pm25ConcentrationMeasurement: { measuredValue: 7.5, minMeasuredValue: 0, maxMeasuredValue: 1000, measurementUnit: 4, measurementMedium: 0 } })]]);
await node('cover', 'Blind', 'Volet salon', [['1', at(D.WindowCoveringDevice.with(all.WindowCoveringServer.with('Lift', 'PositionAwareLift', 'Tilt', 'PositionAwareTilt')), 'c', { windowCovering: { type: 8, currentPositionLiftPercent100ths: 0, targetPositionLiftPercent100ths: 0, currentPositionTiltPercent100ths: 0, targetPositionTiltPercent100ths: 0, endProductType: 8, configStatus: { operational: true, liftPositionAware: true, tiltPositionAware: true } } })]]);
class Lock extends all.DoorLockServer {
  lockDoor() { this.state.lockState = 1; }
  unlockDoor() { this.state.lockState = 2; }
}
await node('lock', 'Front Lock', '', [['1', at(D.DoorLockDevice.with(Lock), 'l', { doorLock: { lockState: 1, lockType: 0, actuatorEnabled: true, operatingMode: 0, supportedOperatingModes: { alwaysSet: 2047, normal: false, vacation: true, privacy: true, noRemoteLockUnlock: true, passage: true } } })]]);
await node('thermostat', 'Thermostat One', '', [['1', at(D.ThermostatDevice.with(all.ThermostatServer.with('Heating', 'Cooling', 'AutoMode')), 't', { thermostat: { localTemperature: 2050, systemMode: 4, controlSequenceOfOperation: 4, occupiedHeatingSetpoint: 2100, occupiedCoolingSetpoint: 2600, minSetpointDeadBand: 20, thermostatRunningMode: 0, absMinHeatSetpointLimit: 700, absMaxHeatSetpointLimit: 3000, absMinCoolSetpointLimit: 1600, absMaxCoolSetpointLimit: 3200 } })]]);
await node('fan', 'Ceiling Fan', '', [['1', at(D.FanDevice.with(all.FanControlServer.with('MultiSpeed', 'Auto', 'Rocking', 'Wind', 'AirflowDirection')), 'f', { fanControl: { fanMode: 0, fanModeSequence: 2, percentSetting: 0, percentCurrent: 0, speedMax: 10, speedSetting: 0, speedCurrent: 0, rockSupport: { rockLeftRight: true }, rockSetting: {}, windSupport: { sleepWind: true, naturalWind: true }, windSetting: {}, airflowDirection: 0 } })]]);
const button = all.SwitchServer.with('MomentarySwitch', 'MomentarySwitchRelease', 'MomentarySwitchLongPress', 'MomentarySwitchMultiPress');
await node('button', 'Two Buttons', '', ['1', '2'].map(k => [k, at(D.GenericSwitchDevice.with(button), 'b' + k, { switch: { numberOfPositions: 2, currentPosition: 0, multiPressMax: 3 } })]));
const info = (n, reachable = true) => ({ bridgedDeviceBasicInformation: { nodeLabel: n, productName: n + ' product', vendorName: 'Old', serialNumber: 'B-' + n, uniqueId: 'b' + n, reachable } });
await node('bridge', 'Bridge', 'Pont', [['1', at(AggregatorEndpoint, 'a'), [
  ['2', at(D.OnOffLightDevice.with(all.BridgedDeviceBasicInformationServer), 'l', { ...info('Lampe pont'), onOff: { onOff: false } })],
  ['3', at(D.ContactSensorDevice.with(all.BridgedDeviceBasicInformationServer), 'c', { ...info('Porte pont'), booleanState: { stateValue: true } })]]]]);

const plain = x => JSON.parse(JSON.stringify(x, (k, v) => typeof v === 'bigint' ? Number(v) : v === undefined ? null : v));
const wait = ms => new Promise(r => setTimeout(r, ms));
http.createServer(async (ask, answer) => {
  let body = ''; for await (const c of ask) body += c;
  try {
    if (ask.method === 'POST') {
      const [id, end, cluster, values] = JSON.parse(body), one = nodes[id];
      if (cluster === 'add') { const e = at(D.OnOffLightDevice.with(all.BridgedDeviceBasicInformationServer), 'n' + end, { ...info(values), onOff: { onOff: false } })(); await one.ends['1'].add(e); one.ends[end] = e; }
      else if (cluster === 'delete') { await one.ends[end].delete(); delete one.ends[end]; }
      else if (cluster === 'stop') { await one.n.cancel(); }
      else if (cluster === 'start') { await one.n.start(); }
      else if (cluster === 'reset') { await one.n.erase(); }
      else if (cluster === 'press') for (let i = 0; i < values; i++) { await one.ends[end].setStateOf('switch', { rawPosition: 1 }); await wait(60); await one.ends[end].setStateOf('switch', { rawPosition: 0 }); await wait(60); }
      else await one.ends[end].setStateOf(cluster, values);
      return answer.end('{}');
    }
    const out = {};
    for (const [id, { n, ends }] of Object.entries(nodes)) {
      out[id] = { code: n.state.commissioning.pairingCodes?.manualPairingCode, paired: n.state.commissioning.commissioned, ends: {} };
      for (const [k, e] of Object.entries(ends)) { const s = {}; for (const c of ['onOff', 'levelControl', 'colorControl', 'windowCovering', 'doorLock', 'thermostat', 'fanControl', 'switch', 'booleanState']) { try { const v = e.stateOf(c); s[c] = Object.fromEntries(Object.keys(Object.getPrototypeOf(v)).concat(Object.keys(v)).map(a => [a, v[a]])); } catch { } } out[id].ends[k] = plain(s); }
    }
    answer.end(JSON.stringify(out));
  } catch (e) { answer.statusCode = 500; answer.end(String(e.stack ?? e)); }
}).listen(5599, '127.0.0.1', () => console.log('devices ready'));
