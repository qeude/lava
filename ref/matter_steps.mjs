// What the Matter tests ask of each virtual device, one after the other: [service, data]. Each list starts from `base`, set on the device itself.
export const STEPS = {
  color: { entity: 'light.color_lamp', base: [['1', 'onOff', { onOff: false }], ['1', 'levelControl', { currentLevel: 128 }]], steps: [
    ['turn_on', { brightness: 120 }], ['turn_on', { hs_color: [240, 80] }], ['turn_on', { xy_color: [0.4, 0.5], brightness: 200 }], ['turn_on', { rgb_color: [255, 80, 20] }],
    ['turn_on', { color_temp_kelvin: 3000 }], ['turn_on', { brightness_step_pct: -20 }], ['turn_on', { brightness_pct: 100, transition: 0.2 }], ['turn_on', { brightness: 0 }], ['toggle', {}], ['toggle', {}]] },
  white: { entity: 'light.lampe_bureau', base: [['1', 'onOff', { onOff: true }], ['1', 'levelControl', { currentLevel: 128 }]], steps: [
    ['turn_on', { color_temp_kelvin: 2700, brightness_pct: 50 }], ['turn_on', { color_temp_kelvin: 9000 }], ['turn_on', { brightness_step: 30 }], ['turn_off', {}], ['turn_on', {}]] },
  dim: { entity: 'light.dim_lamp', base: [['1', 'onOff', { onOff: false }]], steps: [['turn_on', { brightness: 1 }], ['turn_on', { brightness: 255 }], ['turn_off', { transition: 1 }]] },
  onoff: { entity: 'light.simple_lamp', base: [['1', 'onOff', { onOff: false }]], steps: [['turn_on', {}], ['toggle', {}]] },
  plug: { entity: 'switch.prise', base: [['1', 'onOff', { onOff: true }]], steps: [['turn_off', {}], ['toggle', {}]] },
  cover: { entity: 'cover.volet_salon', base: [['1', 'windowCovering', { currentPositionLiftPercent100ths: 0, targetPositionLiftPercent100ths: 0, currentPositionTiltPercent100ths: 0, targetPositionTiltPercent100ths: 0 }]], steps: [
    ['set_cover_position', { position: 30 }], ['set_cover_tilt_position', { tilt_position: 40 }], ['close_cover', {}], ['open_cover', {}], ['stop_cover', {}], ['close_cover_tilt', {}], ['open_cover_tilt', {}]] },
  lock: { entity: 'lock.front_lock', base: [['1', 'doorLock', { lockState: 1 }]], steps: [['unlock', {}], ['lock', { code: '1234' }], ['unlock', {}], ['lock', {}]] },
  thermostat: { entity: 'climate.thermostat_one', base: [['1', 'thermostat', { systemMode: 4, occupiedHeatingSetpoint: 2100, occupiedCoolingSetpoint: 2600 }]], steps: [
    ['set_temperature', { temperature: 19.5 }], ['set_hvac_mode', { hvac_mode: 'cool' }], ['set_temperature', { temperature: 25 }], ['set_hvac_mode', { hvac_mode: 'heat_cool' }], ['set_temperature', { target_temp_low: 18, target_temp_high: 27 }], ['turn_off', {}], ['set_temperature', { temperature: 20, hvac_mode: 'heat' }]] },
  fan: { entity: 'fan.ceiling_fan', base: [['1', 'fanControl', { fanMode: 0, percentSetting: 0 }]], steps: [
    ['turn_on', { percentage: 40 }], ['set_percentage', { percentage: 75 }], ['set_preset_mode', { preset_mode: 'low' }], ['set_preset_mode', { preset_mode: 'natural_wind' }], ['oscillate', { oscillating: true }], ['set_direction', { direction: 'reverse' }], ['turn_off', {}], ['turn_on', {}]] },
  bridge: { entity: 'light.lampe_pont', base: [['2', 'onOff', { onOff: false }]], steps: [['turn_on', {}], ['turn_off', {}]] },
};
// Settings: entity, service, data, back.
export const SETTINGS = [
  ['number.dim_lamp_niveau_a_l_allumage', 'set_value', { value: 100 }, { value: 255 }], ['number.color_lamp_temperature_de_couleur_a_l_allumage', 'set_value', { value: 4000 }, { value: 2700 }],
  ['select.prise_comportement_a_la_mise_sous_tension', 'select_option', { option: 'off' }, { option: 'previous' }], ['switch.volet_salon_inverser_le_sens_du_moteur', 'turn_on', {}, null],
];
// What a device says by itself: device, endpoint, cluster, values, the entity it shows on.
export const SAID = [
  ['sensors', '1', 'temperatureMeasurement', { measuredValue: -512 }, 'sensor.sensor_box_temperature'], ['sensors', '2', 'relativeHumidityMeasurement', { measuredValue: 6050 }, 'sensor.sensor_box_humidite'],
  ['sensors', '4', 'illuminanceMeasurement', { measuredValue: 30001 }, 'sensor.sensor_box_eclairement'], ['sensors', '5', 'occupancySensing', { occupancy: { occupied: true } }, 'binary_sensor.sensor_box_occupation'],
  ['sensors', '6', 'booleanState', { stateValue: false }, 'binary_sensor.sensor_box_door_6'], ['sensors', '6', 'powerSource', { batPercentRemaining: 41 }, 'sensor.sensor_box_batterie'],
  ['sensors', '7', 'booleanState', { stateValue: true }, 'binary_sensor.sensor_box_fuite_d_eau_7'], ['sensors', '8', 'smokeCoAlarm', { smokeState: 2 }, 'binary_sensor.sensor_box_fumee'],
  ['sensors', '9', 'carbonDioxideConcentrationMeasurement', { measuredValue: 1200.5 }, 'sensor.sensor_box_dioxyde_de_carbone'], ['sensors', '9', 'airQuality', { airQuality: 3 }, 'sensor.sensor_box_qualite_de_l_air'],
  ['bridge', '3', 'booleanState', { stateValue: false }, 'binary_sensor.porte_pont'], ['button', '1', 'press', 1, 'event.two_buttons_bouton_1'], ['button', '2', 'press', 2, 'event.two_buttons_bouton_2'],
];
