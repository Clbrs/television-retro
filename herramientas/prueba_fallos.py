"""Prueba los fallos que ya han pasado (servidor lento, error pasajero de Google, aviso con el mando).
Uso: python3 prueba_fallos.py <carpeta de la app> <carpeta con .mp4 fragmentados>"""
import asyncio, json, shutil, subprocess, sys, tempfile, time, urllib.parse, urllib.request
from pathlib import Path
from playwright.async_api import async_playwright

AQUI = Path(__file__).resolve().parent
APP, VIDEOS = Path(sys.argv[1]).resolve(), sys.argv[2]
B, K = 'http://127.0.0.1:8765', 'a' * 64
fallos = []


def pide(ruta, **q):
    return urllib.request.urlopen(f'{B}/{ruta}' + ('?' + urllib.parse.urlencode(q) if q else ''), timeout=10).read().decode()


def bien(que, cond, extra=''):
    print(('  bien  ' if cond else '  MAL   ') + que, extra)
    if not cond: fallos.append(que)


async def abrir(b, tv=False, clave=True, estado_local=None):
    ctx = await b.new_context(viewport={'width': 960, 'height': 540}, bypass_csp=True)
    if estado_local:
        await ctx.add_init_script(f"if (!localStorage.getItem('tv.estado.serieLasTresMellizas')) localStorage.setItem('tv.estado.serieLasTresMellizas', '{json.dumps(estado_local)}')")
    pg = await ctx.new_page()
    pg.on('pageerror', lambda e: bien('sin errores de JavaScript', False, str(e)))
    await pg.goto(f'{B}/?local&script=/script' + ('&tv=1' if tv else '') + (f'#clave={K}' if clave else ''))
    return ctx, pg


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel='chrome', args=['--autoplay-policy=no-user-gesture-required'])

        print('1. El servidor tarda más de 4 s en decir por dónde iba')
        pide('_estado', n=2, t=70)          # otro aparato iba por el 2, minuto 1:10
        pide('_averia', a='estado', espera=7, veces=1)
        ctx, pg = await abrir(b, estado_local={'n': 1, 't': 5, 'ts': int(time.time() * 1000) - 864e5})
        await pg.wait_for_selector('.canal-boton'); await pg.click('.canal-boton')
        await pg.wait_for_function('video.currentTime > 1 && !video.paused', timeout=40000)
        await pg.wait_for_timeout(1500)
        n, t = await pg.evaluate('[canal.cap.n, video.currentTime]')
        bien('sigue por el capítulo 2, minuto 1:10', n == 2 and 69 < t < 90, f'(capítulo {n}, {t:.0f} s)')
        e = json.loads(pide('_estado'))['estado']['serieLasTresMellizas']
        bien('no pisa la posición buena del servidor', e['n'] == 2, str(e))
        await ctx.close()

        print('1b. Otro aparato está esperando el PIN y el servidor tarda')
        pide('_bloqueo=1'); pide('_averia', a='estado', espera=7, veces=1)
        ctx, pg = await abrir(b)
        await pg.wait_for_selector('.canal-boton'); await pg.click('.canal-boton')
        await pg.wait_for_timeout(11000)
        bien('pide el PIN y no suena nada', await pg.evaluate('!$("#pin").hidden && !emision'))
        pide('_bloqueo=0'); await ctx.close()

        for respuesta in ('no', '!fallo'):
            print(f'2. Error pasajero de Google al abrir la app (el servidor contesta «{respuesta}» una vez)')
            pide('_averia', a='catalogo', responde=respuesta, veces=1)
            ctx, pg = await abrir(b)
            await pg.wait_for_timeout(6000)
            bien('la clave sigue guardada', await pg.evaluate('!!clave()'))
            bien('no pide la clave', not await pg.evaluate('$("#candado").classList.contains("visible")'))
            bien('sale el menú', await pg.evaluate('!!$(".canal-boton")'))
            await ctx.close()
            print(f'2b. Lo mismo a mitad de capítulo')
            ctx, pg = await abrir(b)
            await pg.wait_for_selector('.canal-boton'); await pg.click('.canal-boton')
            await pg.wait_for_function('video.currentTime > 0.5 && !video.paused', timeout=40000)
            pide('_averia', a='trozo', responde=respuesta, veces=1)
            await pg.wait_for_timeout(6000)
            bien('no pide la clave', not await pg.evaluate('$("#candado").classList.contains("visible")'))
            bien('sigue sonando', await pg.evaluate('!video.paused'))
            pide('_averia', veces=0); await ctx.close()

        print('2c. Con una clave que de verdad no vale, sí la pide')
        pide('_averia', a='*', responde='no', veces=50)
        ctx, pg = await abrir(b); await pg.wait_for_timeout(5000)
        bien('pide la clave', await pg.evaluate('$("#candado").classList.contains("visible")'))
        pide('_averia', veces=0); await ctx.close()

        print('3. Se corta la conexión en la tele')
        ctx, pg = await abrir(b, tv=True)
        await pg.wait_for_selector('.canal-boton'); await pg.wait_for_timeout(500)
        pide('_averia', a='trozo', responde='!fallo', veces=500)
        await pg.keyboard.press('Enter')
        await pg.wait_for_function('$("#aviso").classList.contains("visible")', timeout=40000)
        await pg.wait_for_timeout(300)
        llega = await pg.evaluate('document.activeElement.id === "reintentar"')
        for _ in range(4):
            if llega: break
            await pg.keyboard.press('ArrowLeft'); llega = await pg.evaluate('document.activeElement.id === "reintentar"')
        bien('se llega al aviso con el mando', llega, await pg.evaluate('document.activeElement.id'))
        bien('dice el motivo', len(await pg.evaluate('($("#aviso-motivo") || {textContent: ""}).textContent')) > 5,
             await pg.evaluate('($("#aviso-motivo") || {textContent: ""}).textContent'))
        await pg.screenshot(path='/tmp/aviso.png')
        pide('_averia', veces=0)
        if llega: await pg.keyboard.press('Enter')
        try: await pg.wait_for_function('video.currentTime > 0.5 && !video.paused && !$("#aviso").classList.contains("visible")', timeout=25000); ok = True
        except Exception: ok = False
        bien('al pulsarlo vuelve la imagen', ok)

        print('3b. Falla el vídeo a mitad: se recupera solo')
        t0 = await pg.evaluate('video.currentTime')
        await pg.evaluate("emision.ms.endOfStream('decode')")
        try: await pg.wait_for_function(f'video.currentTime > {t0} && !video.paused && !$("#aviso").classList.contains("visible")', timeout=30000); ok = True
        except Exception: ok = False
        t1 = await pg.evaluate('video.currentTime')
        bien('sigue solo por donde iba', ok and t1 - t0 < 25, f'({t0:.0f} s → {t1:.0f} s)')
        await ctx.close()

        print('4. El fichero se sustituye en Drive a mitad de capítulo')
        ctx, pg = await abrir(b); await pg.wait_for_selector('.canal-boton'); await pg.click('.canal-boton')
        await pg.wait_for_function('video.currentTime > 0.5 && !video.paused', timeout=40000)
        t0 = await pg.evaluate('video.currentTime')
        pide('_averia', a='trozo', responde='!cambio', veces=1)
        await pg.evaluate("emision.sig < emision.cab.frags.length ? 0 : sintonizar(true)")
        await pg.wait_for_timeout(9000)
        bien('no pide la clave y sigue', await pg.evaluate(f'!$("#candado").classList.contains("visible") && !video.paused && video.currentTime > {t0} && !$("#aviso").classList.contains("visible")'))
        pide('_averia', veces=0); await ctx.close()

        print('5. Memoria de vídeo llena')
        ctx, pg = await abrir(b); await pg.wait_for_selector('.canal-boton')
        await pg.evaluate("(() => { const o = SourceBuffer.prototype.appendBuffer; let n = 0; SourceBuffer.prototype.appendBuffer = function (x) { n++; if (n > 2 && n < 6) throw new DOMException('lleno', 'QuotaExceededError'); return o.call(this, x); }; })()")
        await pg.click('.canal-boton')
        await pg.wait_for_function('video.currentTime > 12 + (canal.t0 ??= video.currentTime) || video.ended', timeout=60000)
        bien('sigue sonando sin aviso', await pg.evaluate('!video.paused && !$("#aviso").classList.contains("visible")')); await ctx.close()

        print('6. Lo de siempre: pasar, elegir, fin de capítulo con PIN y salir')
        await asyncio.sleep(2)              # el aparato anterior guarda su posición al cerrarse: que llegue antes
        pide('_estado', n=1, t=3)
        ctx, pg = await abrir(b); await pg.wait_for_selector('.canal-boton'); await pg.click('.canal-boton')
        await pg.wait_for_function('video.currentTime > 3 && !video.paused', timeout=40000)
        async def pin():
            for d in '12345678': await pg.click(f'#pin-teclas button[data-t="{d}"]')
        await pg.click('#saltar'); await pin()
        await pg.wait_for_function('canal.cap.n === 2 && video.currentTime > 0.5 && !video.paused', timeout=40000); bien('pasa al 2 con el PIN', True)
        await pg.click('#saltar'); await pg.click('#pin-cancelar'); await pg.wait_for_timeout(800); bien('al cancelar sigue sonando', await pg.evaluate('!video.paused && canal.cap.n === 2'))
        await pg.click('#elegir'); await pin(); await pg.wait_for_selector('#selector:not([hidden])'); await pg.click('#selector-lista li:nth-child(3) .cap')
        await pg.wait_for_function('canal.cap.n === 3 && video.currentTime > 0.5 && !video.paused', timeout=40000); bien('elige el 3', True)
        await pg.evaluate("canal.t = 148; sintonizar(true)")
        await pg.wait_for_function('!$("#pin").hidden', timeout=40000)
        bien('al acabar pide PIN y no se puede cancelar', await pg.evaluate('bloqueado() && canal.cap.n === 1 && getComputedStyle($("#pin-cancelar")).visibility === "hidden"'))
        await pg.click('#casa'); await pg.click('.canal-boton'); await pg.wait_for_timeout(1500)
        bien('salir y volver no lo salta', await pg.evaluate('!$("#pin").hidden && !emision'))
        await pin(); await pg.wait_for_function('canal.cap.n === 1 && video.currentTime > 0.5 && !video.paused', timeout=40000); bien('con el PIN empieza el siguiente', True)
        await pg.click('#play'); await pg.wait_for_timeout(300); bien('pausa', await pg.evaluate('video.paused')); await pg.click('#play'); await pg.wait_for_timeout(500); bien('sigue', await pg.evaluate('!video.paused'))
        await ctx.close()

        print('7. Pantalla completa sin el marco')
        pide('_estado', n=1, t=3)
        ctx, pg = await abrir(b); await pg.wait_for_selector('.canal-boton'); await pg.click('.canal-boton')
        suena = 'video.currentTime > 0.5 && !video.paused'
        ocultos = '$("#canal").classList.contains("mandos-ocultos")'
        await pg.wait_for_function(suena, timeout=40000)
        bien('de primeras sale con marco', await pg.evaluate('getComputedStyle($("#tele .marco")).display !== "none" && !document.fullscreenElement'))
        await pg.click('#completa'); await pg.wait_for_timeout(800)
        bien('el vídeo ocupa toda la ventana, sin marco y sin deformar', await pg.evaluate('(() => { const r = video.getBoundingClientRect(); return r.left === 0 && r.top === 0 && r.width === innerWidth && r.height === innerHeight && getComputedStyle(video).objectFit === "contain" && getComputedStyle($("#tele .marco")).display === "none"; })()'))
        bien('el navegador también está a pantalla completa', await pg.evaluate('!!document.fullscreenElement'))
        await pg.mouse.move(200, 200); await pg.wait_for_timeout(4300)
        bien('los mandos se esconden solos', await pg.evaluate(ocultos))
        await pg.mouse.move(260, 240); await pg.wait_for_timeout(100)
        bien('al mover el ratón vuelven', not await pg.evaluate(ocultos))
        await pg.click('#play'); await pg.wait_for_timeout(4300)
        bien('en pausa no se esconden', await pg.evaluate(f'video.paused && !{ocultos}'))
        await pg.click('#play'); await pg.wait_for_function('!video.paused')
        await pg.click('#saltar'); await pg.wait_for_timeout(4300)
        bien('con el PIN no se esconden y el PIN no queda tapado', await pg.evaluate(f'!{ocultos} && $(".pin-caja").getBoundingClientRect().right < $("#mandos").getBoundingClientRect().left'))
        await pg.click('#pin-cancelar'); await pg.wait_for_function('!video.paused')
        await pg.click('#casa'); await pg.wait_for_timeout(500)
        bien('en el menú no queda a pantalla completa', await pg.evaluate('!document.fullscreenElement'))
        await pg.click('.canal-boton'); await pg.wait_for_function(suena, timeout=40000)
        bien('al volver a entrar se acuerda', await pg.evaluate('sinMarco() && !!document.fullscreenElement'))
        await pg.evaluate('document.exitFullscreen()'); await pg.wait_for_timeout(500)   # lo que hace Escape
        bien('al salir con Escape vuelve el marco y sigue sonando', await pg.evaluate('!sinMarco() && !video.paused && localStorage.getItem("tv.sinmarco") === "false"'))
        await ctx.close()

        print('7b. Con el dedo')
        ctx = await b.new_context(viewport={'width': 800, 'height': 360}, has_touch=True, is_mobile=True, bypass_csp=True); pg = await ctx.new_page()
        pg.on('pageerror', lambda e: bien('sin errores de JavaScript', False, str(e)))
        await pg.goto(f'{B}/?local&script=/script#clave={K}'); await pg.wait_for_selector('.canal-boton'); await pg.tap('.canal-boton')
        await pg.wait_for_function(suena, timeout=40000); await pg.tap('#completa'); await pg.wait_for_timeout(4500)
        bien('se esconden', await pg.evaluate(ocultos))
        x, y = await pg.evaluate('(() => { const r = $("#saltar").getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()')
        await pg.touchscreen.tap(x, y); await pg.wait_for_timeout(300)
        bien('el primer toque solo los saca, aunque caiga donde hay un botón', await pg.evaluate(f'!{ocultos} && !video.paused && $("#pin").hidden'))
        await pg.touchscreen.tap(300, 180); await pg.wait_for_timeout(300)
        bien('el segundo pausa', await pg.evaluate('video.paused'))
        await ctx.close()

        print('7c. Con el mando de la tele')
        ctx, pg = await abrir(b, tv=True); await pg.wait_for_selector('.canal-boton'); await pg.wait_for_timeout(500); await pg.keyboard.press('Enter')
        await pg.wait_for_function(suena, timeout=40000); await pg.wait_for_timeout(300)
        for _ in range(5):
            if await pg.evaluate('document.activeElement.id === "completa"'): break
            await pg.keyboard.press('ArrowUp')
        bien('se llega al botón con las flechas', await pg.evaluate('document.activeElement.id === "completa"'))
        await pg.keyboard.press('Enter'); await pg.wait_for_timeout(4300)
        bien('quita el marco y los mandos se esconden con el foco en pausa', await pg.evaluate(f'sinMarco() && {ocultos} && document.activeElement.id === "play"'))
        await pg.keyboard.press('ArrowDown'); await pg.wait_for_timeout(100)
        bien('la primera flecha solo los saca', await pg.evaluate(f'!{ocultos} && document.activeElement.id === "play" && !video.paused'))
        await pg.wait_for_timeout(4300); await pg.keyboard.press('Enter'); await pg.wait_for_timeout(300)
        bien('OK con los mandos escondidos pausa', await pg.evaluate('video.paused'))
        await pg.evaluate('atrasTV()'); await pg.wait_for_timeout(300)
        bien('Atrás vuelve al menú', await pg.evaluate('!$("#menu").hidden'))
        await ctx.close(); await b.close()


copia = Path(tempfile.mkdtemp()) / 'app'
shutil.copytree(APP, copia, ignore=shutil.ignore_patterns('.git', 'android-tv'))
js = copia / 'app.js'
js.write_text('\n'.join("const URL_PUBLICADA = '';" if l.startswith('const URL_PUBLICADA') else l for l in js.read_text(encoding='utf-8').split('\n')), encoding='utf-8')
sim = subprocess.Popen([sys.executable, str(AQUI / 'simulador.py'), str(copia), VIDEOS])
try:
    time.sleep(1.5); asyncio.run(main())
finally:
    sim.terminate(); shutil.rmtree(copia.parent, ignore_errors=True)
print('\nTODO BIEN' if not fallos else f'\n{len(fallos)} MAL')
sys.exit(1 if fallos else 0)
