// 20.2961, -85.8245 → "20.2961°N, 85.8245°W"
export const formatCoords = (lat, lng) =>
  `${Math.abs(lat).toFixed(4)}°${lat >= 0 ? 'N' : 'S'}, ${Math.abs(lng).toFixed(4)}°${lng >= 0 ? 'E' : 'W'}`

// Backend integrity state → UI status bucket.
//   verified            → 'verified'    (file re-hashed and matched)
//   compromised/missing → 'compromised' (tampered, ledger row altered, or file gone)
//   unverified / null   → 'pending'     (sealed but never re-checked: shown as UNCHECKED)
export const statusFromIntegrity = (integrity) =>
  integrity === 'verified' ? 'verified'
    : integrity === 'compromised' || integrity === 'missing' ? 'compromised'
    : 'pending'

export const STATUS_LABEL = { verified: 'VERIFIED', compromised: 'COMPROMISED', pending: 'UNCHECKED' }
