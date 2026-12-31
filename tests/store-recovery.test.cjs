/* Exercise real store controller functions in an isolated JS context. No HTTP. */
const test=require('node:test'),assert=require('node:assert/strict');
const vm=require('node:vm'),fs=require('node:fs');
const source=fs.readFileSync(require('node:path').join(__dirname,'../app/static/store.js'),'utf8');
function setup(saved,reply){
 const nodes=new Map();
 const document={body:{dataset:{page:'checkout'}},querySelector(selector){if(!nodes.has(selector))nodes.set(selector,{innerHTML:'',textContent:'',addEventListener(){},classList:{add(){},remove(){}}});return nodes.get(selector);}};
 const storage=new Map(saved?[['novaPayment',JSON.stringify(saved)]]:[]),calls=[];
 const context={document,sessionStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},location:{href:'',search:''},URLSearchParams,Intl,crypto:{randomUUID:()=> 'fixture-payment-key'},setTimeout,clearTimeout,FormData:class{}};
 const controller=source.slice(0,source.lastIndexOf('(async()=>'));
 vm.createContext(context);vm.runInContext(controller,context);
 context.reply=async path=>{calls.push(path);return reply(path);};
 vm.runInContext('user={id:7};api=reply;',context);
 return {context,calls,storage};
}
test('Reload recovers a submitted payment before reading an emptied cart',async()=>{
 const saved={submitted:true,user_id:7,cart_version:2,idempotency_key:'fixture-payment-key'};
 const x=setup(saved,async path=>{assert.equal(path,'/payments/fixture-payment-key');return {order:{id:42}};});
 await vm.runInContext('checkoutPage()',x.context);
 assert.equal(x.context.location.href,'/confirmation?id=42');
 assert.equal(x.storage.has('novaPayment'),false);assert.equal(x.calls.length,1);
});
test('Uncertain recovery keeps the key and does not submit another payment',async()=>{
 const x=setup({submitted:true,user_id:7,cart_version:2,idempotency_key:'fixture-payment-key'},async()=>{throw new Error('network unavailable');});
 await assert.rejects(vm.runInContext('checkoutPage()',x.context),/network unavailable/);
 assert.equal(x.storage.has('novaPayment'),true);assert.equal(x.calls.length,1);
});
test('A saved reference from another account is not recovered',async()=>{
 const x=setup({submitted:true,user_id:8,idempotency_key:'foreign-reference'},async path=>{
  if(path==='/cart')return {items:[],count:0,version:3};if(path==='/wallet')return {balance_cents:2500000};throw Error('Unexpected path');
 });
 await vm.runInContext('checkoutPage()',x.context);
 assert.deepEqual(x.calls,['/cart','/wallet']);assert.equal(x.context.location.href,'');
});
