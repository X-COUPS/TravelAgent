const fs = require('node:fs')
for (const file of ['swagger-ui.css','swagger-ui-bundle.js','LICENSE']) {
  fs.copyFileSync('node_modules/swagger-ui-dist/'+file,'dist/'+file)
}
fs.writeFileSync('dist/api-docs.html','<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>TravelAgent API</title><link rel="stylesheet" href="/swagger-ui.css"><div id="api"></div><script src="/swagger-ui-bundle.js"></script><script src="/swagger-local.js"></script></html>')
fs.writeFileSync('dist/swagger-local.js',`SwaggerUIBundle({url:'/openapi.json',dom_id:'#api',validatorUrl:null,requestInterceptor:r=>{r.headers['X-Travel']='1';return r}})`)

// Package the OCR runtime and compact language models with the local app.
fs.mkdirSync("dist/ocr",{recursive:true})
for (const name of ["worker.min.js","worker.min.js.LICENSE.txt"]) {
  fs.copyFileSync("node_modules/tesseract.js/dist/"+name,"dist/ocr/"+name)
}
for (const name of ["tesseract-core-lstm.wasm.js","tesseract-core-simd-lstm.wasm.js","tesseract-core-relaxedsimd-lstm.wasm.js","LICENSE"]) {
  fs.copyFileSync("node_modules/tesseract.js-core/"+name,"dist/ocr/"+name)
}
for(const lang of ["chi_sim","eng","fra"]) {
  const file=lang+".traineddata.gz"
  fs.copyFileSync("node_modules/@tesseract.js-data/"+lang+"/4.0.0_best_int/"+file,"dist/ocr/"+file)
}
