// Test double for the identity/broker module only. Fixed fixture subjects, no network.
export function approved(env, subject) {
  return env.PILOT_SUBJECTS.split(',').includes(subject)
}
export async function getMcpOAuthSession(_request, env) {
  return env.fixtureSession
}
export async function handleMcpOAuth() {
  return undefined
}
export function mcpOAuthBrokerConfig(env) {
  return { issuer: new URL(env.MCP_RESOURCE_URL).origin, resource: env.MCP_RESOURCE_URL }
}
