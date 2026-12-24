// Check the possible values of the parameter, not unrelated fields of an object.
function hasNumericType(schema, seen) {
  if (!schema || typeof schema !== 'object' || seen.has(schema)) return false
  seen.add(schema)
  const types = Array.isArray(schema.type) ? schema.type : [schema.type]
  if (types.includes('integer') || types.includes('number')) return true
  for (const key of ['anyOf', 'oneOf', 'allOf']) {
    if (schema[key]?.some(branch => hasNumericType(branch, seen))) return true
  }
  return hasNumericType(schema.items, seen)
}

module.exports = function noNumericIds(schema) {
  if (hasNumericType(schema, new Set())) {
    return [{ message: 'Use an opaque string identifier such as a UUID instead of a numeric ID.' }]
  }
}
