'use strict';
// Export only the two pinned, indexed-color APNG files shipped with this skill.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const zlib = require('node:zlib');
const artwork = new Map([
  ['worldifact', ['ikona.png', '4bd46e50ad3e448f0386021bd9201518fd77f9f9a3ba88a911bce6f0afe9481c']],
  ['earth', ['ziemia.png', 'b3cc31f983b4c7d2362862109dbd7576b7e9e0d023396cc6a6a9297f5e50001b']]
]);
const join = buffers => Buffer.concat(buffers);
function chunk(type, data) {
  const b = Buffer.alloc(12 + data.length);
  b.writeUInt32BE(data.length);
  b.write(type, 4, 'ascii');
  data.copy(b, 8);
  let crc = -1;
  for (const byte of b.subarray(4, -4)) {
    crc ^= byte;
    for (let k=0; k<8; k++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  b.writeUInt32BE((~crc) >>> 0, b.length-4);
  return b;
}
function parse(b) {
  const header = [b.subarray(0,8)], frames = [];
  let palette;
  for (let i=8; i<b.length; ) {
    const n = b.readUInt32BE(i);
    const type = b.toString('ascii',i+4,i+8);
    const data = b.subarray(i+8,i+8+n);
    if (type === 'PLTE') palette = data;
    if (['IHDR','PLTE','tRNS','acTL'].includes(type)) header.push(b.subarray(i,i+12+n));
    if (type === 'IDAT' || type === 'fdAT') frames.push(data.subarray(type==='fdAT' ? 4 : 0));
    i += n+12;
  }
  if (frames.length !== 12 || palette.length !== 48) throw Error('Unsupported asset');
  return {header,frames,palette};
}
function animatedPng({header,frames}, ms) {
  const out = [...header];
  let seq=0;
  for (const data of frames) {
    const ctl = Buffer.alloc(26);
    ctl.writeUInt32BE(seq++);
    ctl.writeUInt32BE(256,4);
    ctl.writeUInt32BE(256,8);
    ctl.writeUInt16BE(ms,20);
    ctl.writeUInt16BE(1000,22);
    out.push(chunk('fcTL',ctl));
    if (seq===1) out.push(chunk('IDAT',data));
    else {
      const prefix = Buffer.alloc(4);
      prefix.writeUInt32BE(seq++);
      out.push(chunk('fdAT',join([prefix,data])));
    }
  }
  out.push(chunk('IEND',Buffer.alloc(0)));
  return join(out);
}
// Both original PNGs have 4-bit pixels, filter 0 and a full canvas per frame.
function indices(data) {
  const packed=zlib.inflateSync(data,{maxOutputLength:129*256});
  if (packed.length !== 129*256) throw Error('Unexpected image size');
  const pixels=Buffer.alloc(256*256);
  let pos=0;
  for (let y=0;y<256;y++) {
    if (packed[129*y]!==0) throw Error('Unexpected filter');
    for (let x=1;x<=128;x++) {
      const pair=packed[129*y+x];
      pixels[pos++]=pair>>>4;
      pixels[pos++]=pair&15;
    }
  }
  return pixels;
}
// Reset before the GIF dictionary reaches 512 entries to keep codes at 9 bits.
function lzw(pixels) {
  const bytes=[], dict=new Map();
  let acc=0, bits=0;
  function emit(code) {
    acc |= code<<bits;
    bits+=9;
    while (bits>=8) { bytes.push(acc&255); acc>>>=8; bits-=8; }
  }
  emit(256);
  let prefix=pixels[0];
  for (let i=1;i<pixels.length;i++) {
    const key=(prefix<<8)|pixels[i];
    if (dict.has(key)) prefix=dict.get(key);
    else {
      emit(prefix);
      if (dict.size>=248) { emit(256); dict.clear(); }
      else dict.set(key,258+dict.size);
      prefix=pixels[i];
    }
  }
  emit(prefix); emit(257);
  if (bits) bytes.push(acc&255);
  const blocks=[Buffer.from([8])];
  for(let i=0;i<bytes.length;i+=255) {
    const payload=bytes.slice(i,i+255);
    blocks.push(Buffer.from([payload.length,...payload]));
  }
  blocks.push(Buffer.from([0]));
  return join(blocks);
}
function gif({frames,palette},ms) {
  const out=[Buffer.from('GIF89a'),Buffer.from([0,1,0,1,0xf7,0,0]),palette,
    Buffer.alloc(768-palette.length),Buffer.from([33,255,11]),Buffer.from('NETSCAPE2.0'),
    Buffer.from([3,1,0,0,0])];
  for (const frame of frames) {
    out.push(Buffer.from([33,249,4,9,ms/10,0,0,0,44,0,0,0,0,0,1,0,1,0]),lzw(indices(frame)));
  }
  out.push(Buffer.from([59]));
  return join(out);
}
function main(args) {
  const [design,filename,dir='forward',delay='200']=args;
  if (args.length<2 || args.length>4 || !artwork.has(design) ||
      !/^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}\.(png|gif)$/.test(filename) ||
      !['forward','reverse'].includes(dir) || !/^[1-9][0-9]{1,3}$/.test(delay) ||
      +delay<50 || +delay>1000 || +delay%10!==0) {
    throw Error('Usage: node runicon.cjs worldifact|earth NAME.png|NAME.gif [forward|reverse] [50-1000 ms, step 10]');
  }
  const [file,digest]=artwork.get(design);
  const bytes=fs.readFileSync(path.join(__dirname,'..','assets',file));
  if (crypto.createHash('sha256').update(bytes).digest('hex')!==digest) throw Error('Icon integrity check failed');
  const parsed=parse(bytes);
  if (dir==='reverse') parsed.frames=[parsed.frames[0],...parsed.frames.slice(1).reverse()];
  const output=filename.endsWith('.gif') ? gif(parsed,+delay) :
    (dir==='forward' && delay==='200' ? bytes : animatedPng(parsed,+delay));
  fs.writeFileSync(filename,output,{flag:'wx',mode:0o600});
  console.log(JSON.stringify({filename,design,direction:dir,frameMs:+delay,cycleMs:12*delay,
    frames:12,size:output.length,sha256:crypto.createHash('sha256').update(output).digest('hex')}));
}
try {main(process.argv.slice(2));}
catch(e) {console.error(e.code==='EEXIST' ? 'Choose an unused filename' : e.message);process.exitCode=1;}
