import { useState } from 'react'
import LocationCombo from './LocationCombo'

const INITIAL_VALUES = {
  current_location: '',
  pickup_location: '',
  dropoff_location: '',
  current_cycle_used_hours: 0,
  driver_name: '',
  driver_number: '',
  co_driver_name: '',
  carrier_name: '',
  carrier_address: '',
  vehicle_numbers: '',
  commodity: '',
  load_number: '',
  cycle_type: '70_8',
  adverse_driving: false,
  use_sleeper_berth: false,
}

// Pre-built scenarios that exercise different parts of the HOS engine.
// Each preset is a *full* set of form values so loading it produces a
// ready-to-submit form without manual editing.
const SAMPLE_TRIPS = [
  {
    id: 'short',
    name: 'Short trip — single day, no fuel stop',
    overrides: {
      current_location: 'Chicago, IL',
      pickup_location: 'Indianapolis, IN',
      dropoff_location: 'Louisville, KY',
      current_cycle_used_hours: 5,
      driver_name: 'Jane Driver',
      driver_number: '1234567',
      co_driver_name: '',
      carrier_name: 'Acme Transport',
      carrier_address: '123 Main St, Chicago, IL',
      vehicle_numbers: 'TR-101 / TL-202',
      commodity: 'General freight',
      load_number: 'LD-1001',
      cycle_type: '70_8',
      adverse_driving: false,
      use_sleeper_berth: false,
    },
  },
  {
    id: 'long',
    name: 'Long trip — multi-day with fuel stop',
    overrides: {
      current_location: 'Chicago, IL',
      pickup_location: 'Atlanta, GA',
      dropoff_location: 'Miami, FL',
      current_cycle_used_hours: 10,
      driver_name: 'Carlos Ramirez',
      driver_number: '2345678',
      co_driver_name: '',
      carrier_name: 'Continental Freight',
      carrier_address: '500 Industrial Blvd, Atlanta, GA',
      vehicle_numbers: 'TR-220 / TL-540',
      commodity: 'Dry goods, palletized',
      load_number: 'LD-2042',
      cycle_type: '70_8',
      adverse_driving: false,
      use_sleeper_berth: false,
    },
  },
  {
    id: 'cycle-exhausted',
    name: 'Cycle exhausted — forces 34-hour restart at start',
    overrides: {
      current_location: 'Chicago, IL',
      pickup_location: 'Indianapolis, IN',
      dropoff_location: 'Atlanta, GA',
      current_cycle_used_hours: 70,
      driver_name: 'Sarah Thompson',
      driver_number: '3456789',
      co_driver_name: '',
      carrier_name: 'Midwest Hauling Co.',
      carrier_address: '750 Warehouse Rd, Joliet, IL',
      vehicle_numbers: 'TR-310 / TL-411',
      commodity: 'Construction supplies',
      load_number: 'LD-3033',
      cycle_type: '70_8',
      adverse_driving: false,
      use_sleeper_berth: false,
    },
  },
  {
    id: 'adverse',
    name: 'Adverse driving conditions — 13h driving cap',
    overrides: {
      current_location: 'Dallas, TX',
      pickup_location: 'Houston, TX',
      dropoff_location: 'New Orleans, LA',
      current_cycle_used_hours: 8,
      driver_name: 'Miguel Hernández',
      driver_number: '4567890',
      co_driver_name: 'Linda Park',
      carrier_name: 'Gulf Coast Logistics',
      carrier_address: '88 Port Ave, Houston, TX',
      vehicle_numbers: 'TR-405 / TL-906',
      commodity: 'Refrigerated produce',
      load_number: 'LD-4051',
      cycle_type: '70_8',
      adverse_driving: true,
      use_sleeper_berth: false,
    },
  },
  {
    id: 'sleeper',
    name: 'Sleeper berth — rests render in row 2',
    overrides: {
      current_location: 'Phoenix, AZ',
      pickup_location: 'Albuquerque, NM',
      dropoff_location: 'Denver, CO',
      current_cycle_used_hours: 6,
      driver_name: 'Rachel Kim',
      driver_number: '5678901',
      co_driver_name: '',
      carrier_name: 'Southwest Express',
      carrier_address: '212 Desert Way, Phoenix, AZ',
      vehicle_numbers: 'TR-512 / TL-712',
      commodity: 'Electronics, packaged',
      load_number: 'LD-5099',
      cycle_type: '70_8',
      adverse_driving: false,
      use_sleeper_berth: true,
    },
  },
]

export default function TripForm({ onSubmit, loading }) {
  const [values, setValues] = useState(INITIAL_VALUES)

  const setField = (field, value) =>
    setValues((v) => ({ ...v, [field]: value }))

  const update = (field) => (e) => setField(field, e.target.value)

  const loadSample = (id) => {
    const sample = SAMPLE_TRIPS.find((s) => s.id === id)
    if (!sample) return
    setValues((v) => ({ ...v, ...sample.overrides }))
  }

  const driverNumberInvalid =
    values.driver_number !== '' && !/^\d{7}$/.test(values.driver_number)

  const handleSubmit = (e) => {
    e.preventDefault()
    if (driverNumberInvalid) return
    onSubmit({
      ...values,
      current_cycle_used_hours: Number(values.current_cycle_used_hours),
    })
  }

  return (
    <form className="trip-form" onSubmit={handleSubmit}>
      <div className="trip-form-samples">
        <label htmlFor="sample-trip-select">Sample scenarios:</label>
        <select
          id="sample-trip-select"
          defaultValue=""
          onChange={(e) => {
            if (e.target.value) loadSample(e.target.value)
            e.target.value = ''
          }}
        >
          <option value="" disabled>Load a preset…</option>
          {SAMPLE_TRIPS.map((s) => (
            <option key={s.id} value={s.id}>{s.name}</option>
          ))}
        </select>
      </div>

      <div className="form-grid">
        <LocationCombo
          label="Current location"
          value={values.current_location}
          onChange={(v) => setField('current_location', v)}
          required
        />
        <LocationCombo
          label="Pickup location"
          value={values.pickup_location}
          onChange={(v) => setField('pickup_location', v)}
          required
        />
        <LocationCombo
          label="Dropoff location"
          value={values.dropoff_location}
          onChange={(v) => setField('dropoff_location', v)}
          required
        />
        <Field label="Cycle hours used" required>
          <input
            type="number"
            min={0}
            max={values.cycle_type === '60_7' ? 60 : 70}
            step={0.25}
            value={values.current_cycle_used_hours}
            onChange={update('current_cycle_used_hours')}
            required
          />
        </Field>
        <Field label="Cycle type">
          <select
            value={values.cycle_type}
            onChange={update('cycle_type')}
          >
            <option value="70_8">70 hours / 8 days (operates daily)</option>
            <option value="60_7">60 hours / 7 days</option>
          </select>
        </Field>
        <Field label="Driver name">
          <input value={values.driver_name} onChange={update('driver_name')} />
        </Field>
        <Field label="Driver number (7 digits)">
          <input
            value={values.driver_number}
            onChange={(e) => {
              // Restrict to numeric input, max 7 chars.
              const digits = e.target.value.replace(/\D/g, '').slice(0, 7)
              setField('driver_number', digits)
            }}
            inputMode="numeric"
            pattern="\d{7}"
            maxLength={7}
            placeholder="e.g. 1234567"
            aria-invalid={driverNumberInvalid}
          />
          {driverNumberInvalid && (
            <small className="field-error">
              Must be exactly 7 numeric digits.
            </small>
          )}
        </Field>
        <Field label="Co-driver name">
          <input
            value={values.co_driver_name}
            onChange={update('co_driver_name')}
            placeholder="Leave blank if none"
          />
        </Field>
        <Field label="Carrier name">
          <input value={values.carrier_name} onChange={update('carrier_name')} />
        </Field>
        <Field label="Carrier address">
          <input value={values.carrier_address} onChange={update('carrier_address')} />
        </Field>
        <Field label="Vehicle numbers">
          <input value={values.vehicle_numbers} onChange={update('vehicle_numbers')} />
        </Field>
        <Field label="Commodity">
          <input value={values.commodity} onChange={update('commodity')} />
        </Field>
        <Field label="Load number">
          <input value={values.load_number} onChange={update('load_number')} />
        </Field>
      </div>

      <fieldset className="trip-form-toggles">
        <legend>HOS options</legend>
        <label className="toggle">
          <input
            type="checkbox"
            checked={values.adverse_driving}
            onChange={(e) => setField('adverse_driving', e.target.checked)}
          />
          <span>
            <strong>Adverse driving conditions</strong>
            <small>
              Allows up to 13 h of driving and a 16 h window when an
              unforeseen condition (sudden weather, accident) is encountered.
              Does not raise the 60/70 h cycle cap.
            </small>
          </span>
        </label>
        <label className="toggle">
          <input
            type="checkbox"
            checked={values.use_sleeper_berth}
            onChange={(e) => setField('use_sleeper_berth', e.target.checked)}
          />
          <span>
            <strong>Use sleeper berth for required rests</strong>
            <small>
              The 10-hour daily reset and the 34-hour restart are recorded
              as Sleeper Berth instead of Off Duty.
            </small>
          </span>
        </label>
      </fieldset>

      <button
        type="submit"
        disabled={loading || driverNumberInvalid}
      >
        {loading ? 'Planning…' : 'Plan trip'}
      </button>
    </form>
  )
}

function Field({ label, required, children }) {
  return (
    <label className="field">
      <span>{label}{required && <em> *</em>}</span>
      {children}
    </label>
  )
}
