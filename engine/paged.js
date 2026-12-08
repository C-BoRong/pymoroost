mergeInto(LibraryManager.library, {
  fd_read__deps: ['$doReadv','$SYSCALLS','$Asyncify'],
  fd_read: (fd,iov,count,out) => {
    var stream=SYSCALLS.getStreamFromFD(fd), asset=stream.node.roostAsset;
    if(!asset){HEAPU32[out>>2]=doReadv(stream,iov,count);return 0;}
    var offset=stream.position, vectors=[],total=0;
    for(var i=0;i<count;i++){var p=(iov>>2)+2*i,n=HEAPU32[p+1];vectors.push([HEAPU32[p],n]);total+=n;}
    var length=Math.min(total,Math.max(0,asset.size-offset));
    function deliver(bytes){var used=0;for(var v of vectors){var n=Math.min(v[1],bytes.length-used);if(used===bytes.length)break;if(!n)continue;HEAPU8.set(bytes.subarray(used,used+n),v[0]);used+=n;}stream.position=offset+used;HEAPU32[out>>2]=used;return 0;}
    if(Asyncify.state===Asyncify.State.Normal){var hit=window.roost.pages.hit(asset,offset,length);if(hit)return deliver(hit);}
    return Asyncify.handleAsync(async()=>deliver(await window.roost.pages.read(asset,offset,length)));
  }
});
