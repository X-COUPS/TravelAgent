const fs = require('node:fs')
for (const file of ['swagger-ui.css','swagger-ui-bundle.js','LICENSE']) {
  fs.copyFileSync('node_modules/swagger-ui-dist/'+file,'dist/'+file)
}
fs.writeFileSync('dist/api-docs.html','<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>TravelAgent API</title><link rel="stylesheet" href="/swagger-ui.css"><div id="api"></div><script src="/swagger-ui-bundle.js"></script><script src="/swagger-local.js"></script></html>')
fs.writeFileSync('dist/swagger-local.js',`SwaggerUIBundle({url:'/openapi.json',dom_id:'#api',validatorUrl:null,requestInterceptor:r=>{r.headers['X-Travel']='1';return r}})`)
