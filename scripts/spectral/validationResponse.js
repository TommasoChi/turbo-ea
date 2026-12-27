// Restrict the input exemption to top-level HTTP operations. Keep OWASP's
// original check for nested response maps (including callbacks).
module.exports = function validationResponse(responses, _options, { path, documentInventory }) {
  if (path.length === 4) {
    const [, route, method] = path
    const item = documentInventory.resolved.paths[route]
    const operation = item[method]
    if (!route.includes('{') && !item.parameters?.length &&
        !operation.parameters?.length && !operation.requestBody) return
  }
  if (!['400', '422', '4XX'].some(code => Object.hasOwn(responses, code))) {
    return [{ message: 'Missing error response of either 400, 422 or 4XX.' }]
  }
}
