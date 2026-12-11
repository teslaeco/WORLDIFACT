using W = import "/workerd/workerd.capnp";
const config :W.Config = (services=[
  (name="bundle-smoke", worker=(compatibilityDate="2026-09-11", globalOutbound="storage",
    modules=[(name="test.mjs", esModule=embed "bundle-test.mjs")],
    bindings=[(name="STUDIO", service="studio")])),
  (name="studio",worker=(compatibilityDate="2026-09-11",globalOutbound="storage",
    modules=[(name="studio.mjs", esModule=embed "studio.mjs")],
    bindings=[(name="PRIVATE_STORE",service="storage"),
      (name="PILOT_SUBJECTS",text="00000000-0000-4000-8000-000000000001,00000000-0000-4000-8000-000000000002"),
      (name="MCP_RESOURCE_URL",text="https://studio-test.invalid/mcp"),
      (name="MCP_OAUTH_ENABLED",text="true"),
      (name="MCP_OAUTH_CLIENT_IDS",text="https://chatgpt.com/oauth/fixture/client.json"),
      (name="MCP_OAUTH_REDIRECT_URIS",text="https://chatgpt.com/connector/oauth/fixture")])),
  (name="storage",worker=(compatibilityDate="2026-09-11",
    modules=[(name="fixture.mjs",esModule="export default {async fetch(r){if(r.url === 'http://store/limit' && r.method === 'POST') return new Response(null,{status:204});throw Error('Unexpected request in offline fixture')}}")]))
]);
