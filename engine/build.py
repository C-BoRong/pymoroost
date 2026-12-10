"""Build a game-independent SDL2 runtime from a clean, pinned CPyMO checkout."""
import argparse
import concurrent.futures
import os
from pathlib import Path
from dialogue_layout import patch_dialogue
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent

def replace(path, old, new, count=1):
    text = path.read_text('utf-8-sig')
    if text.count(old) != count:
        raise RuntimeError(f'upstream changed: {path}: {old[:50]}')
    path.write_text(text.replace(old, new), encoding='utf-8')


def build(src, out, cc):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for directory in ('cpymo', 'cpymo-backends/include', 'cpymo-backends/sdl2', 'stb', 'endianness.h'):
            shutil.copytree(src / directory, root / directory, ignore=shutil.ignore_patterns('.git', 'SDL', 'build.*'))
        sdl = root / 'cpymo-backends/sdl2'
        main = sdl / 'main.c'
        text = main.read_text('utf-8-sig')
        pos = text.index('#ifdef __EMSCRIPTEN__', text.index('static void ensure_save_dir'))
        end = text.index('#endif', pos) + len('#endif')
        assert 'FS.mount(IDBFS' in text[pos:end]
        main.write_text(text[:pos] + text[end:], encoding='utf-8')
        shutil.copyfile(HERE / 'movie.c', root / 'cpymo/cpymo_movie.c')
        shutil.copyfile(HERE / 'bridge.c', sdl / 'roost_bridge.c')
        slot = root / 'cpymo/cpymo_save.c'
        glob = root / 'cpymo/cpymo_save_global.c'
        sync = 'EM_ASM(FS.syncfs(false, function(err) {}););'
        replace(slot, '#include <emscripten.h>', 'extern void roost_commit(const char *name);')
        replace(slot, sync, 'char name[16]; cpymo_save_get_filename(name, save_id); roost_commit(name);')
        replace(glob, '#include <emscripten.h>', 'extern void roost_commit(const char *name);')
        txt = glob.read_text('utf-8')
        assert txt.count(sync) == 2
        glob.write_text(txt.replace(sync, 'roost_commit("global.csav");', 1).replace(sync, 'roost_commit("config.csav");', 1), encoding='utf-8')
        # The virtual game path is fixed; no user's game is preloaded at link time.
        replace(main, 'return EMSCRIPTEN_GAMEDIR;', 'return "/game";')
        replace(main, 'gamedir = EMSCRIPTEN_GAMEDIR;', 'gamedir = "/game";')
        # Use normal engine shutdown so global unlocks and settings reach the NAS before navigation.
        replace(main, 'extern float mouse_wheel;', 'if (EM_ASM_INT({ return !!window.roost.exitRequested; })) goto EXIT;\n\t\textern float mouse_wheel;')
        replace(main, 'else SDL_Delay(16);', 'else SDL_Delay(16);\n\t\temscripten_sleep(1);')
        replace(main, 'EXIT:\n\tcpymo_engine_free(&engine);', 'EXIT:\n\tcpymo_engine_free(&engine);\n\tEM_ASM({ window.roost.finished(); });')
        mixer = sdl / 'cpymo_backend_audio_sdl2_mixer.c'
        replace(mixer, 'bgm = Mix_LoadMUS(path);', 'extern void roost_buffer_music(const char *); roost_buffer_music(path);\n\tbgm = Mix_LoadMUS(path);')
        native_menu = root / 'cpymo/cpymo_rmenu.c'
        replace(native_menu, '#include "cpymo_prelude.h"', '#include "cpymo_prelude.h"\n#include <emscripten.h>')
        replace(native_menu, 'rmenu->menu.draw_type = cpymo_backend_image_draw_type_ui_element;', '''rmenu->menu.draw_type = cpymo_backend_image_draw_type_ui_element;
        int action = EM_ASM_INT({return window.roost.takeAction();});
        if(action<0){extern int roost_rmenu(void);action=roost_rmenu();if(action<0)action=8;}
        if(action==8 || (action>=0 && action<=6 && (!e->select_img.selections || (action!=0 && action!=3 && action!=4))))return cpymo_rmenu_ok(e,action,0,false);return cpymo_rmenu_ok(e,8,0,false);''')
        inp = sdl / 'cpymo_backend_input.c'
        replace(inp, 'return out;', '''int mask=EM_ASM_INT({return window.roost.inputMask();});
        out.up |= !!(mask&1); out.down |= !!(mask&2); out.left |= !!(mask&4); out.right |= !!(mask&8);
        out.ok |= !!(mask&16); out.cancel |= !!(mask&32); out.skip |= !!(mask&64); out.hide_window |= !!(mask&128);
        return out;''')
        replace(inp, '#include "cpymo_import_sdl2.h"', '#include "cpymo_import_sdl2.h"\n#include <emscripten.h>')
        replace(main, 'bool need_to_redraw = false;', 'if (EM_ASM_INT({return window.roost.overlayOpen();})) { emscripten_sleep(30); continue; }\n\t\tbool need_to_redraw = false;')
        # Route the engine's own entry points (including script commands) to DOM dialogs.
        replace(slot.parent / 'cpymo_save_ui.c', 'error_t cpymo_save_ui_enter(cpymo_engine *e, bool is_load_ui)\n{', '''extern int roost_slot(int);
error_t cpymo_save_ui_enter(cpymo_engine *e, bool is_load_ui)
{
    int n=roost_slot(is_load_ui);
    if(n<0 || n>=31 || (!is_load_ui && !n))return CPYMO_ERR_SUCC;
    if(!is_load_ui)return cpymo_save_write(e,n);
    FILE *f=cpymo_save_open_read(e,n);if(!f)return CPYMO_ERR_CAN_NOT_OPEN_FILE;
    error_t result=cpymo_save_load_savedata(e,f);fclose(f);return result;
''')
        replace(slot.parent / 'cpymo_config_ui.c','error_t cpymo_config_ui_enter(cpymo_engine *e)\n{','''extern int roost_config(int *);
error_t cpymo_config_ui_enter(cpymo_engine *e)
{
    int v[6]={0};for(int i=0;i<3;i++)v[i]=(int)(cpymo_audio_get_channel_volume(i,&e->audio)*10+.5f);
    v[3]=e->gameconfig.textspeed;v[4]=e->gameconfig.fontsize;v[5]=e->config_skip_already_read_only;
    if(roost_config(v)){for(int i=0;i<3;i++)cpymo_audio_set_channel_volume(i,&e->audio,v[i]/10.0f);
    e->gameconfig.textspeed=v[3];e->gameconfig.fontsize=v[4];e->config_skip_already_read_only=v[5];return cpymo_save_config_save(e);}return CPYMO_ERR_SUCC;
''')
        sel=slot.parent/'cpymo_select_img.c'
        replace(sel,'#include "cpymo_prelude.h"','#include "cpymo_prelude.h"\n#include <emscripten.h>\nextern int roost_choice(void);')
        replace(sel,'sel->ok_callback = &cpymo_select_img_ok_callback_default;', '''sel->ok_callback = &cpymo_select_img_ok_callback_default;
        EM_ASM({window.roost.nextChoices=[];window.roost.choiceSheet=UTF8ToString($0,$1);},image_name_or_empty_when_select_imgs.begin,image_name_or_empty_when_select_imgs.len);''')
        replace(sel,'sel->image = e->select_img.select_img_image;', '''EM_ASM({window.roost.nextChoices.push({sheet:window.roost.choiceSheet,enabled:!!$0});},enabled);
        sel->image = e->select_img.select_img_image;''')
        replace(sel,'sel->w /= 2;', '''EM_ASM({window.roost.nextChoices.push({image:UTF8ToString($0,$1),enabled:!!$2});},image_name.begin,image_name.len,enabled);
        sel->w /= 2;''')
        replace(sel,'s->h = (int)fontsize + 1;', '''EM_ASM({window.roost.nextChoices.push({text:UTF8ToString($0,$1),enabled:!!$2});},text.begin,text.len,enabled);
        s->h = (int)fontsize + 1;''')
        replace(sel,'if (o->selections) {\n\t\tcpymo_key_pluse_update', '''if (o->selections && o==&e->select_img && e->interpreter && e->interpreter->script && !cpymo_str_equals_str_ignore_case(cpymo_str_pure(e->interpreter->script->script_name), e->gameconfig.startscript) && !cpymo_ui_enabled(e)) {
            int n=roost_choice();if(n==-4){extern error_t cpymo_config_ui_enter(cpymo_engine*);return cpymo_config_ui_enter(e);}if(n==-3 || (n==-2 && o->save_enabled)){extern error_t cpymo_save_ui_enter(cpymo_engine*,bool);return cpymo_save_ui_enter(e,n==-3);}if(n>=0 && (size_t)n<o->all_selections && o->selections[n].enabled)return cpymo_select_img_ok(e,n,o->selections[n].hash,o);return CPYMO_ERR_SUCC;
        }
        if (o->selections) {
            cpymo_key_pluse_update''')
        hist=slot.parent/'cpymo_backlog.c'
        header=slot.parent/'cpymo_backlog.h'
        header.write_text(header.read_text('utf-8-sig').replace('#ifdef ENABLE_TEXT_EXTRACT','#if defined(ENABLE_TEXT_EXTRACT) || defined(__EMSCRIPTEN__)'),encoding='utf8')
        text=hist.read_text('utf-8-sig');idx=text.index('static ',text.index('b->next_record_to_write = ('))
        hist.write_text('#include <emscripten.h>\n'+text[:idx].replace('#ifdef ENABLE_TEXT_EXTRACT','#if defined(ENABLE_TEXT_EXTRACT) || defined(__EMSCRIPTEN__)')+text[idx:],encoding='utf8')
        replace(hist,'error_t cpymo_backlog_ui_enter(cpymo_engine *e)\n{','''extern int roost_history(void);
error_t cpymo_backlog_ui_enter(cpymo_engine *e)
{
    EM_ASM({window.roost.lines=[];});
    for(size_t j=0;j<CPYMO_BACKLOG_MAX_RECORDS;j++){size_t i=(e->backlog.next_record_to_write+CPYMO_BACKLOG_MAX_RECORDS-1-j)%CPYMO_BACKLOG_MAX_RECORDS;cpymo_backlog_record *rec=&e->backlog.records[i];if(rec->text)EM_ASM({window.roost.lines.push({i:$0,name:$1?UTF8ToString($1):'',text:UTF8ToString($2),voice:!!$3});},i,rec->name_str,rec->text,rec->vo_filename[0]);}
    for(;;){int i=roost_history();if(i<0||i>=CPYMO_BACKLOG_MAX_RECORDS)break;cpymo_backlog_record *rec=&e->backlog.records[i];if(rec->text&&rec->vo_filename[0])cpymo_audio_vo_play(e,cpymo_str_pure(rec->vo_filename));}return CPYMO_ERR_SUCC;
''')
        loader = slot.parent/'cpymo_assetloader.c'
        replace(loader,'*pixels = stbi_load(path, w, h, NULL, c);','''char *encoded=NULL; size_t encoded_size=0;
        error_t read_err=cpymo_utils_loadfile(path,&encoded,&encoded_size);
        *pixels=(read_err==CPYMO_ERR_SUCC && encoded_size<=2147483647)?stbi_load_from_memory((const unsigned char*)encoded,(int)encoded_size,w,h,NULL,c):NULL;
        if(!*pixels)printf("[Error] Image %s (%zu bytes): %s\\n",path,encoded_size,stbi_failure_reason());free(encoded);''')
        # SDL already matches the canvas backing store to its CSS size and DPR.
        # Keep its layout/input path; only rerasterize the font at drawable scale.
        text_backend = sdl / 'cpymo_backend_text.c'
        shutil.copyfile(HERE / 'text_hidpi.h', sdl / 'roost_text_hidpi.h')
        replace(text_backend, '    cpymo_backend_image img;', """    cpymo_backend_image img, hd_img;
    char *utf8;
    int hd_density;""")
        replace(text_backend, 'float scale, float baseline);',
                'float scale, float baseline);\n#include "roost_text_hidpi.h"')
        replace(text_backend, '    *out = t;', """    t->hd_density = 0;
    t->hd_img = NULL;
    t->utf8 = malloc((size_t)text.len + 1);
    if (t->utf8) {
        memcpy(t->utf8, text.begin, text.len);
        t->utf8[text.len] = 0;
    }
    *out = t;""")
        replace(text_backend, '    cpymo_backend_image_free(tt->img);', """    if (tt->hd_img) cpymo_backend_image_free(tt->hd_img);
    free(tt->utf8);
    cpymo_backend_image_free(tt->img);""")
        replace(text_backend, '    SDL_SetTextureColorMod((SDL_Texture *)t->img, 255', """    float sx, sy;
    SDL_RenderGetScale(renderer, &sx, &sy);
    int density = (int)ceilf(fmaxf(sx, sy) - .001f);
    if (density > 1) roost_prepare_text(t, density);
    cpymo_backend_image img = density > 1 && t->hd_img ? t->hd_img : t->img;
    int tex_w = t->width, tex_h = t->height;
    if (img == t->hd_img) { tex_w *= density; tex_h *= density; }
    SDL_SetTextureColorMod((SDL_Texture *)img, 255""")
        replace(text_backend, '    SDL_SetTextureColorMod((SDL_Texture *)t->img, col.r',
                '    SDL_SetTextureColorMod((SDL_Texture *)img, col.r')
        replace(text_backend, '        t->img,\n        0,\n        0,\n        t->width,\n        t->height,',
                '        img,\n        0,\n        0,\n        tex_w,\n        tex_h,', count=2)
        patch_dialogue(slot.parent, sdl, replace)
        ports = ['-sUSE_SDL=2', '-sUSE_SDL_MIXER=2', '-sSDL2_MIXER_FORMATS=mp3,ogg']
        flags = ['-O2', '-DNDEBUG', '-DDISABLE_MOVIE', '-DDISABLE_FFMPEG_AUDIO', '-DENABLE_SDL2_MIXER_AUDIO_BACKEND', '-DSDL2_MIXER_AUDIO_BACKEND_CHUNK_SIZE=2048', '-Wno-error=implicit-function-declaration', *ports]
        sources = [*sorted((root / 'cpymo').glob('*.c')), *sorted(sdl.glob('*.c'))]
        def compile_one(item):
            i, p = item
            obj = root / f'obj{i}.o'
            subprocess.run([cc, *flags, '-c', str(p), '-o', str(obj)], check=True)
            return str(obj)
        first = compile_one((0, sources[0]))
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, os.cpu_count() or 1)) as pool:
            objs = [first, *pool.map(compile_one, enumerate(sources[1:], 1))]
        subprocess.run([cc, *objs, '-O2', *ports, '--js-library', str(HERE / 'paged.js'), '-sASYNCIFY_IMPORTS=fd_read', '-sASYNCIFY', '-sASYNCIFY_STACK_SIZE=131072', '-sALLOW_MEMORY_GROWTH', '-sFORCE_FILESYSTEM', '-sEXPORTED_RUNTIME_METHODS=FS,addRunDependency,removeRunDependency', '-sENVIRONMENT=web', '-o', str(out / 'cpymo.js')], check=True)

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('src', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--cc', default=shutil.which('emcc') or 'emcc')
    a = p.parse_args()
    build(a.src.resolve(), a.out.resolve(), a.cc)
