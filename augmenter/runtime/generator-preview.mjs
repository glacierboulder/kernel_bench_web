import fs from 'node:fs/promises';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { previewDrawStrategy } from './draw-strategy.mjs';

export async function generatorPreview(options) {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(),'kf-gen-'));
  const file = path.join(directory,'preview.sock');
  let active;
  const sockets=new Set();
  const server=net.createServer(socket=>{
    sockets.add(socket);
    socket.on('error',()=>{});
    socket.once('close',()=>sockets.delete(socket));
    socket.setTimeout(40000,()=>socket.destroy());
    let input='', received=false;
    const reply=value=>socket.end(JSON.stringify(value)+'\n');
    socket.setEncoding('utf8');
    socket.on('data',chunk=>{
      if(received)return;
      input+=chunk;
      if(Buffer.byteLength(input)>320*1024){
        received=true;
        return reply({error:'strategy preview input exceeds its byte limit'});
      }
      const end=input.indexOf('\n');
      if(end<0)return;
      received=true;
      socket.setTimeout(0);
      if(active)return reply({error:'an experiment is already running'});
      active=Promise.resolve().then(()=>{
        const request=JSON.parse(input.slice(0,end));
        return request.public_original
          ? options.publicOriginal(request.public_original)
          : request.submit
          ? options.submit(request.submit)
          : request.inspect
          ? options.inspect(request.inspect)
          : request.cpp
          ? options.cpp(request.cpp)
          : previewDrawStrategy(request,{...options,scratch:directory});
      })
        .then(result=>reply({result}),error=>reply({error:error.message})).finally(()=>{active=undefined;});
    });
  });
  server.maxConnections=4;
  try{
    await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(file,resolve);});
    await fs.chmod(file,0o600);
  }catch(error){
    if(server.listening)await new Promise(resolve=>server.close(resolve));
    await fs.rm(directory,{recursive:true,force:true});
    throw error;
  }
  return {file,async close(){
    for(const socket of sockets)socket.destroy();
    await new Promise(resolve=>server.close(resolve));
    await active;
    await fs.rm(directory,{recursive:true,force:true});
  }};
}
