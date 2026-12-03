import {encodeReference} from './file-input.js';

export async function selectSubject(ref) {
  const image = new Image();
  image.src = ref.dataUrl;
  await image.decode();
  const dialog = document.createElement('dialog');
  dialog.style.cssText = 'max-width:min(94vw,650px);max-height:90vh;overflow:auto;padding:1rem;background:#102534;color:white';
  const heading = document.createElement('h3');
  heading.textContent = 'Zaznacz obiekt na zdjęciu';
  const instructions = document.createElement('p');
  instructions.textContent = 'Dotknij kolejnych punktów wzdłuż obrysu. Obszar poza zaznaczeniem będzie przezroczysty.';
  const view = document.createElement('canvas');
  view.width = image.naturalWidth;
  view.height = image.naturalHeight;
  view.style.cssText = 'display:block;width:auto;height:auto;max-width:100%;max-height:55vh;cursor:crosshair;touch-action:manipulation';
  const points = [];
  const undo = document.createElement('button');
  const cancel = document.createElement('button');
  const apply = document.createElement('button');
  for (const [button,label] of [[undo,'Cofnij punkt'],[cancel,'Anuluj'],[apply,'Zastosuj obrys']]) {
    button.type = 'button';
    button.textContent = label;
  }
  const status = document.createElement('p');
  status.setAttribute('role','status');
  function path(context) {
    context.beginPath();
    points.forEach(([x,y],index) => index ? context.lineTo(x,y) : context.moveTo(x,y));
    context.closePath();
  }
  function draw() {
    const context = view.getContext('2d');
    context.clearRect(0,0,view.width,view.height);
    context.drawImage(image,0,0);
    path(context);
    context.strokeStyle = '#45ffbf';
    context.lineWidth = Math.max(2, view.width / 160);
    context.stroke();
    context.fillStyle = '#45ffbf';
    for (const [x,y] of points) {
      context.beginPath(); context.arc(x,y,context.lineWidth*1.4,0,Math.PI*2); context.fill();
    }
    undo.disabled = !points.length;
    const twiceArea = points.reduce((total,[x,y],i) => {
      const [nextX,nextY] = points[(i+1)%points.length];
      return total + x*nextY - nextX*y;
    },0);
    apply.disabled = points.length < 3 || Math.abs(twiceArea) < 2;
    status.textContent = 'Liczba punktów: ' + points.length;
  }
  view.onclick = event => {
    const rect = view.getBoundingClientRect();
    points.push([(event.clientX-rect.left)*view.width/rect.width,(event.clientY-rect.top)*view.height/rect.height]);
    draw();
  };
  undo.onclick = () => { points.pop(); draw(); };
  dialog.append(heading,instructions,view,status,undo,cancel,apply);
  document.body.append(dialog);
  return new Promise((resolve,reject) => {
    let result = null;
    dialog.onclose = () => { dialog.remove(); resolve(result); };
    cancel.onclick = () => dialog.close();
    apply.onclick = () => {
      try {
        const canvas = document.createElement('canvas');
        canvas.width=view.width; canvas.height=view.height;
        const ctx = canvas.getContext('2d');
        path(ctx); ctx.clip(); ctx.drawImage(image,0,0);
        result = {...ref, originalSha: null, masked: true, dataUrl: encodeReference(canvas)};
        dialog.close();
      } catch (error) { reject(error); dialog.close(); }
    };
    draw(); dialog.showModal();
  });
}
