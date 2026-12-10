// Generate an indexed PNG tangent-space normal map a few scanlines at a time.
const enc=new TextEncoder(),table=Uint32Array.from({length:256},(_,v)=>{for(let i=0;i<8;i++)v=v&1?0xedb88320^(v>>>1):v>>>1;return v>>>0});
function chunk(type,body){
 const out=new Uint8Array(body.length+12),view=new DataView(out.buffer);view.setUint32(0,body.length);out.set(enc.encode(type),4);out.set(body,8);
 let crc=0xffffffff;for(let i=4;i<out.length-4;i++)crc=table[(crc^out[i])&255]^(crc>>>8);view.setUint32(out.length-4,(crc^0xffffffff)>>>0);return out;
}
export async function surfaceMap(kind,size){
 if(![1024,4096,8192].includes(size))throw Error('Nieznana rozdzielczość.');
 const head=new Uint8Array(13),hd=new DataView(head.buffer);hd.setUint32(0,size);hd.setUint32(4,size);head[8]=8;head[9]=3;
 const palette=new Uint8Array(64*3);
 for(let p=0;p<64;p++){const x=((p&7)-3.5)*4.2,y=((p>>3)-3.5)*4.2;palette.set([128+x,128+y,128+Math.sqrt(127**2-x*x-y*y)],3*p);}
 const sin=(i,k)=>Math.sin(2*Math.PI*i*k/size),fx=Float32Array.from({length:size},(_,i)=>sin(i,kind==='wood'?38:kind==='fabric'?104:71)),mx=Float32Array.from({length:size},(_,i)=>sin(i,kind==='metal'?3:kind==='wood'?191:421));
 const compression=new CompressionStream('deflate'),writer=compression.writable.getWriter(),result=new Response(compression.readable).arrayBuffer();let seeded=143637;
 for(let y=0;y<size;y+=32){const lines=new Uint8Array((size+1)*32);
  for(let j=0;j<32;j++){let yy=y+j,fy=sin(yy,kind==='metal'?491:kind==='fabric'?104:89),my=sin(yy,kind==='metal'?1301:293),shift=Math.round(7*sin(yy,3));let p=j*(size+1)+1;
   for(let x=0;x<size;x++){seeded=(Math.imul(seeded,1664525)+1013904223)>>>0;let n=((seeded>>>26)-32)/32;
    let a=fx[(x+shift+size)%size],b=mx[x];
    let dx=kind==='wood'?2*a+1.05*b:kind==='metal'?.44*b:kind==='fabric'?2.35*a*(1+.23*fy):1.15*a+.9*b;
    let dy=kind==='metal'?2.2*fy+.9*my:kind==='wood'?.55*fy:kind==='fabric'?2.2*fy*(1-.23*a):1.3*fy+.72*my;
    lines[p++]=Math.max(0,Math.min(7,Math.round(3.5+dx+.46*n)))+8*Math.max(0,Math.min(7,Math.round(3.5+dy-.39*n)));
   }
  }
  await writer.write(lines);if(y%512===0)await new Promise(r=>setTimeout(r,0));
 }
 await writer.close();const compressed=new Uint8Array(await result);
 return new Uint8Array(await new Blob([Uint8Array.of(137,80,78,71,13,10,26,10),chunk('IHDR',head),chunk('PLTE',palette),chunk('IDAT',compressed),chunk('IEND',new Uint8Array())]).arrayBuffer());
}
