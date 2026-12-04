// Prepared reference copies stay in this browser and are separated by account.
// Original project-file storage remains the responsibility of the upload API.
export const REFERENCE_DB='worldifact-home-references-v21';
const STORE='drafts',VIEWS=new Set(['other','front','back','left','right','detail']);
export function validateReferences(value){
 if(!Array.isArray(value)||value.length>24)throw Error('Nieprawidłowy zapis obrazów referencyjnych.');
 let bytes=0;
 for(const p of value){
  if(!p||typeof p.name!=='string'||p.name.length>120||!VIEWS.has(p.view)||typeof p.dataUrl!=='string'||!/^data:image\/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+=*$/.test(p.dataUrl)||p.dataUrl.length>2796227||!Number.isSafeInteger(p.originalBytes)||p.originalBytes<0)throw Error('Nieprawidłowy zapis obrazu referencyjnego.');
  bytes+=p.originalBytes;
 }
 if(bytes>99000000)throw Error('Maksymalnie 24 pliki, łącznie 99 MB.');
 return value;
}
function key(owner){return typeof owner==='string'&&owner?'account:'+owner:'guest';}
async function database(){
 return new Promise((resolve,reject)=>{
  const request=indexedDB.open(REFERENCE_DB,1);
  request.onupgradeneeded=()=>request.result.createObjectStore(STORE);
  request.onsuccess=()=>resolve(request.result);
  request.onerror=()=>reject(Error('Nie można otworzyć zapisu referencji. Nie wysłano zadania.'));
  request.onblocked=()=>reject(Error('Zapis referencji jest zablokowany przez inną kartę.'));
 });
}
export async function readReferences(owner){
 const db=await database();
 try{return await new Promise((resolve,reject)=>{
  const tx=db.transaction(STORE,'readonly'),request=tx.objectStore(STORE).get(key(owner));let value;
  request.onsuccess=()=>{value=request.result};
  tx.oncomplete=()=>{try{resolve(validateReferences(value===undefined?[]:value))}catch(e){reject(e)}};
  tx.onabort=tx.onerror=()=>reject(Error('Nie można odzyskać referencji. Generowanie jest wstrzymane.'));
 })}finally{db.close()}
}
export async function writeReferences(owner,photos){
 const value=structuredClone(validateReferences(photos)),db=await database();
 try{await new Promise((resolve,reject)=>{
  const tx=db.transaction(STORE,'readwrite');tx.objectStore(STORE).put(value,key(owner));
  tx.oncomplete=()=>resolve();
  tx.onabort=tx.onerror=()=>reject(Error('Nie udało się zapisać referencji. Sprawdź wolne miejsce w przeglądarce; nie wysłano zadania.'));
 })}finally{db.close()}
}

