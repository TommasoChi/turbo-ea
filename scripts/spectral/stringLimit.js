// Match OWASP's string-limit check. Binary multipart files have byte limits,
// not character limits. An unbounded file must still fail the check.
module.exports = function stringLimit(schema) {
  if (['maxLength', 'enum', 'const'].some(key => Object.hasOwn(schema, key))) return
  const bytes = schema['x-maxBytes']
  if (schema.format === 'binary' && Number.isSafeInteger(bytes) && bytes > 0) return
  return [{ message: 'Schema of type string must specify maxLength, enum, or const.' }]
}
