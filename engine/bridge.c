#include <emscripten.h>
EM_ASYNC_JS(void, roost_commit, (const char *ptr), {
    const name = UTF8ToString(ptr);
    await window.roost.commit(name, FS.readFile('/game/save/' + name));
});
EM_ASYNC_JS(void, roost_movie, (const char *ptr), {
    await window.roost.movie(UTF8ToString(ptr));
});

// SDL_mixer reads compressed music from its audio callback, which cannot await a NAS read.
EM_ASYNC_JS(void, roost_buffer_music, (const char *ptr), {
    const path=UTF8ToString(ptr), node=FS.lookupPath(path).node;
    const old=window.roost.music;
    if(old && old.node!==node){old.node.contents=null;old.node.roostAsset=old.asset;window.roost.music=null;}
    const asset=node.roostAsset;
    if(asset){const data=await window.roost.pages.read(asset,0,asset.size);node.contents=data;node.roostAsset=null;window.roost.music={node,asset};}
});

EM_ASYNC_JS(int,roost_slot,(int load),{return await window.roost.pickSlot(!!load,FS.readdir('/game/save'));});
EM_ASYNC_JS(int,roost_config,(int *v),{const a=Array.from(HEAP32.subarray(v>>2,(v>>2)+6));const res=await window.roost.configure(a);if(!res)return 0;HEAP32.set(res,v>>2);return 1;});
EM_ASYNC_JS(int,roost_choice,(void),{return await window.roost.choose(window.roost.nextChoices);});

EM_ASYNC_JS(int,roost_rmenu,(void),{return await window.roost.readMenu();});

EM_ASYNC_JS(int,roost_history,(void),{return await window.roost.history(window.roost.lines);});
