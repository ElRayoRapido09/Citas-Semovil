import sys
import html
import json
import time
import datetime
import winsound
import urllib.parse
import urllib.request
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    StaleElementReferenceException,
    ElementClickInterceptedException,
    ElementNotInteractableException,
    NoSuchWindowException,
    InvalidSessionIdException,
    WebDriverException,
)

# ==============================================================================
# DATOS DEL USUARIO (Asígnales tus valores antes de ejecutar el script)
# ==============================================================================

CORREO = ""          # Tu correo electrónico o teléfono de Llave CDMX
CONTRASENA = ""      # Tu contraseña de Llave CDMX
LINEA_CAPTURA = ""   # Tu línea de captura 

# ==============================================================================
# NOTIFICACIÓN TELEGRAM
# ==============================================================================
TELEGRAM_BOT_TOKEN = ""
TELEGRAM_CHAT_ID = ""   

# ==============================================================================
# CONFIGURACIÓN GENERAL
# ==============================================================================
URL_CITAS = "https://app.semovi.cdmx.gob.mx/citas/citas/seleccionar-vehiculo"
ESPERA_CARGA_CALENDARIO = 3.0  # Segundos de espera tras seleccionar cada sede para que cargue su calendario
PAUSA_ENTRE_MODULOS = 0.5      # Segundos de espera adicional entre cada sede
PAUSA_ENTRE_CICLOS = 1.0       # Segundos antes de reiniciar toda la lista de sedes


def instalar_monitor_red(driver):
    """Inyecta un contador ligero de peticiones XHR/fetch para esperar a Livewire y FullCalendar."""
    driver.execute_script(
        """
        if (!window.__semoviNetTracker) {
            window.__activeRequests = 0;
            window.__lastRequestEnd = Date.now();

            const origSend = XMLHttpRequest.prototype.send;
            XMLHttpRequest.prototype.send = function(...args) {
                window.__activeRequests++;
                this.addEventListener('loadend', () => {
                    window.__activeRequests = Math.max(0, window.__activeRequests - 1);
                    window.__lastRequestEnd = Date.now();
                });
                return origSend.apply(this, args);
            };

            if (window.fetch) {
                const origFetch = window.fetch;
                window.fetch = function(...args) {
                    window.__activeRequests++;
                    return origFetch.apply(this, args).finally(() => {
                        window.__activeRequests = Math.max(0, window.__activeRequests - 1);
                        window.__lastRequestEnd = Date.now();
                    });
                };
            }
            window.__semoviNetTracker = true;
        }
        """
    )


def esperar_actualizacion_livewire(driver, espera_inicial=0.4, timeout=15):
    """Espera a que terminen las peticiones AJAX de Livewire/FullCalendar."""
    instalar_monitor_red(driver)
    time.sleep(espera_inicial)
    fin = time.time() + timeout
    while time.time() < fin:
        listo = driver.execute_script(
            """
            const sinPeticiones = (window.__activeRequests || 0) === 0;
            const estable = (Date.now() - (window.__lastRequestEnd || 0)) >= 300;
            return sinPeticiones && estable;
            """
        )
        if listo:
            break
        time.sleep(0.15)


def click_seguro(driver, elemento):
    """Desplaza el elemento a la vista y hace clic de forma segura."""
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", elemento)
    time.sleep(0.2)
    try:
        elemento.click()
    except Exception:
        driver.execute_script("arguments[0].click();", elemento)


def iniciar_sesion_y_navegar(driver, wait):
    """Realiza el inicio de sesión en Llave CDMX (si es necesario) y navega hasta el selector #modulo."""
    print(f"[1/6] Abriendo {URL_CITAS} ...")
    driver.get(URL_CITAS)

    # Esperar a saber si redirigió a Llave CDMX o si la sesión ya estaba activa en SEMOVI
    WebDriverWait(driver, 30).until(
        lambda d: "llave.cdmx.gob.mx" in d.current_url or "app.semovi.cdmx.gob.mx" in d.current_url
    )

    # 1. Inicio de sesión en Llave CDMX (solo si redirigió al login)
    if "llave.cdmx.gob.mx" in driver.current_url or driver.find_elements(By.ID, "frmLogin:txtCorreo"):
        print("[2/6] Esperando formulario de inicio de sesión (Llave CDMX)...")
        input_correo = wait.until(EC.visibility_of_element_located((By.ID, "frmLogin:txtCorreo")))
        input_password = wait.until(EC.visibility_of_element_located((By.ID, "frmLogin:txtPassword")))

        input_correo.clear()
        input_correo.send_keys(CORREO)
        # Disparamos blur porque PrimeFaces registra el campo en el evento blur
        driver.execute_script("arguments[0].blur();", input_correo)
        time.sleep(0.4)

        input_password.clear()
        input_password.send_keys(CONTRASENA)
        driver.execute_script("arguments[0].blur();", input_password)
        time.sleep(0.4)

        btn_ingresar = wait.until(EC.element_to_be_clickable((By.ID, "frmLogin:btnIngresar")))
        click_seguro(driver, btn_ingresar)

        # Esperar redirección de regreso al sistema de citas de SEMOVI
        print("      Esperando acceso al portal de citas SEMOVI...")
        WebDriverWait(driver, 120).until(EC.url_contains("app.semovi.cdmx.gob.mx"))
    else:
        print("[2/6] Sesión activa detectada en SEMOVI.")

    # 2. Clic en el botón "Agendar cita" (si muestra la pantalla intermedia de bienvenida)
    print("[3/6] Buscando botón 'Agendar cita'...")
    xpath_agendar = (
        "//a[contains(@href, 'seleccionar-vehiculo') and contains(normalize-space(.), 'Agendar cita')]"
        " | //a[contains(normalize-space(.), 'Agendar cita')]"
    )
    xpath_licencias = "//summary[.//h3[contains(normalize-space(.), 'LICENCIAS Y PERMISOS DE CONDUCIR PARA MENORES')]]"

    WebDriverWait(driver, 30).until(
        lambda d: d.find_elements(By.XPATH, xpath_agendar) or d.find_elements(By.XPATH, xpath_licencias)
    )
    botones_agendar = driver.find_elements(By.XPATH, xpath_agendar)
    if botones_agendar and botones_agendar[0].is_displayed():
        click_seguro(driver, botones_agendar[0])

    # 3. Clic en "LICENCIAS Y PERMISOS DE CONDUCIR PARA MENORES"
    print("[4/6] Seleccionando 'LICENCIAS Y PERMISOS DE CONDUCIR PARA MENORES'...")
    summary_licencias = wait.until(EC.element_to_be_clickable((By.XPATH, xpath_licencias)))
    click_seguro(driver, summary_licencias)

    # 4. Clic en "LICENCIA TIPO A"
    print("      Seleccionando 'LICENCIA TIPO A'...")
    xpath_tipo_a = "//summary[.//h5[normalize-space(.)='LICENCIA TIPO A']]"
    summary_tipo_a = wait.until(EC.element_to_be_clickable((By.XPATH, xpath_tipo_a)))
    click_seguro(driver, summary_tipo_a)

    # 5. Clic en "Continuar" de "EXPEDICIÓN DE LICENCIA TIPO A PERMANENTE (2024)"
    print("[5/6] Seleccionando 'EXPEDICIÓN DE LICENCIA TIPO A PERMANENTE (2024)' -> Continuar...")
    css_continuar = r'button[wire\:click="selectTramite(333)"]'
    btn_continuar = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, css_continuar)))
    click_seguro(driver, btn_continuar)

    # 6. Ingresar Línea de Captura y dar clic en "Validar información"
    print("[6/6] Ingresando línea de captura y validando información...")
    input_lc = wait.until(
        EC.visibility_of_element_located((By.CSS_SELECTOR, 'input#parametro-15, input[name="linea_captura"]'))
    )
    input_lc.clear()
    input_lc.send_keys(LINEA_CAPTURA)
    driver.execute_script(
        """
        arguments[0].dispatchEvent(new Event('input', { bubbles: true }));
        arguments[0].dispatchEvent(new Event('change', { bubbles: true }));
        """,
        input_lc,
    )
    time.sleep(0.3)

    xpath_validar = "//button[@type='submit' and contains(normalize-space(.), 'Validar información')]"
    btn_validar = wait.until(EC.element_to_be_clickable((By.XPATH, xpath_validar)))
    click_seguro(driver, btn_validar)

    # Esperar a que cargue el selector de módulos (#modulo)
    print("      Esperando carga de sedes/módulos...")
    WebDriverWait(driver, 60).until(EC.visibility_of_element_located((By.ID, "modulo")))
    instalar_monitor_red(driver)
    print("¡Listo! Iniciando monitoreo continuo de citas en Noviembre y Diciembre.\n")


def obtener_lista_modulos(driver):
    """Obtiene todas las opciones válidas (valor, nombre) del menú desplegable #modulo."""
    select_el = WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.ID, "modulo")))
    modulos = []
    for opt in select_el.find_elements(By.TAG_NAME, "option"):
        val = (opt.get_attribute("value") or "").strip()
        texto = " ".join(opt.text.split())
        es_oculto = opt.get_attribute("hidden") is not None
        if val and not es_oculto and "Seleccione" not in texto:
            modulos.append((val, texto))
    return modulos


def obtener_mes_actual_calendario(driver):
    """Devuelve el número de mes (1-12) visible actualmente en el FullCalendar, o None si aún no carga."""
    celdas = driver.find_elements(
        By.CSS_SELECTOR, ".fc-daygrid-body td.fc-day:not(.fc-day-other)"
    )
    for celda in celdas:
        fecha = celda.get_attribute("data-date")  # Formato YYYY-MM-DD
        if fecha and len(fecha) >= 7:
            try:
                return int(fecha.split("-")[1])
            except ValueError:
                continue
    return None


def seleccionar_modulo(driver, mod_val):
    """Selecciona un módulo por su value en #modulo y espera a que el calendario se actualice."""
    instalar_monitor_red(driver)
    select_el = WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.ID, "modulo")))
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", select_el)
    valor_actual = select_el.get_attribute("value")
    if valor_actual != mod_val:
        try:
            Select(select_el).select_by_value(mod_val)
        except (ElementClickInterceptedException, ElementNotInteractableException):
            driver.execute_script(
                """
                const sel = arguments[0];
                sel.value = arguments[1];
                sel.dispatchEvent(new Event('input', { bubbles: true }));
                sel.dispatchEvent(new Event('change', { bubbles: true }));
                """,
                select_el,
                mod_val,
            )
        esperar_actualizacion_livewire(driver, espera_inicial=ESPERA_CARGA_CALENDARIO, timeout=15)

    # Esperar a que la tabla del calendario esté presente
    WebDriverWait(driver, 20).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, ".fc-daygrid-body td.fc-day"))
    )


def ir_a_mes(driver, mes_objetivo):
    """
    Posiciona el calendario en mes_objetivo (11 = Noviembre, 12 = Diciembre).
    Devuelve True si logró posicionarse en ese mes, False si el botón está deshabilitado.
    """
    mes_actual = obtener_mes_actual_calendario(driver)
    if mes_actual == mes_objetivo:
        return True

    if mes_actual == 12 and mes_objetivo == 11:
        # Si ya estamos en diciembre en la fecha real del sistema, noviembre ya pasó
        if datetime.date.today().month == 12:
            return False
        botones_prev = driver.find_elements(
            By.CSS_SELECTOR, "button.fc-prev-button:not([disabled])"
        )
        if not botones_prev:
            return False
        click_seguro(driver, botones_prev[0])
        esperar_actualizacion_livewire(driver, espera_inicial=1.5, timeout=12)
        return obtener_mes_actual_calendario(driver) == 11

    if mes_actual == 11 and mes_objetivo == 12:
        xpath_next = "//button[@title='Mes siguiente' or contains(@class, 'fc-next-button')]"
        botones_next = driver.find_elements(By.XPATH, xpath_next)
        if not botones_next or botones_next[0].get_attribute("disabled") is not None:
            return False
        click_seguro(driver, botones_next[0])
        esperar_actualizacion_livewire(driver, espera_inicial=1.5, timeout=12)
        return obtener_mes_actual_calendario(driver) == 12

    return obtener_mes_actual_calendario(driver) == mes_objetivo


def obtener_fechas_candidatas_mes(driver, mes_objetivo):
    """
    Obtiene todas las fechas (YYYY-MM-DD) del mes objetivo que no han pasado,
    recorriendo cada día del calendario en orden.
    """
    prefijo_mes = f"-{mes_objetivo:02d}-"
    fechas = driver.execute_script(
        """
        const prefijo = arguments[0];
        const celdas = document.querySelectorAll('.fc-daygrid-body td.fc-day:not(.fc-day-other)');
        const resultado = [];
        for (const td of celdas) {
            if (td.classList.contains('fc-day-past')) continue;
            const fecha = td.getAttribute('data-date') || '';
            if (fecha.includes(prefijo)) {
                resultado.push(fecha);
            }
        }
        return resultado;
        """,
        prefijo_mes,
    )
    return fechas or []


def dia_esta_en_verde(driver, fecha_str):
    """
    Verifica si la celda del día (data-date="YYYY-MM-DD") aparece pintada en color VERDE
    y no en vino/guinda rgb(98, 17, 50), transparente ni gris.
    """
    return bool(
        driver.execute_script(
            """
            const fecha = arguments[0];
            const td = document.querySelector(
                `.fc-daygrid-body td.fc-day:not(.fc-day-other)[data-date="${fecha}"]`
            );
            if (!td || td.classList.contains('fc-day-past') || td.classList.contains('fc-day-disabled')) {
                return false;
            }

            function esColorVerde(colorStr) {
                if (!colorStr || colorStr === 'transparent') return false;
                const s = colorStr.trim().toLowerCase();
                if (s === 'green') return true;
                const m = s.match(/rgba?\\(\\s*(\\d+)\\s*,\\s*(\\d+)\\s*,\\s*(\\d+)(?:\\s*,\\s*([\\d.]+))?\\s*\\)/);
                if (!m) return false;
                const r = parseInt(m[1], 10);
                const g = parseInt(m[2], 10);
                const b = parseInt(m[3], 10);
                const a = m[4] !== undefined ? parseFloat(m[4]) : 1.0;

                // Ignorar transparente
                if (a <= 0.05) return false;
                // En cualquier tono de verde (incluido verde-gob #10312B / #235B4E y verde estándar),
                // el canal verde domina claramente sobre el rojo y no es azul.
                return (g > r + 12) && (g >= b - 15);
            }

            const candidatos = [
                ...td.querySelectorAll('.fc-bg-event, .fc-event, .fc-daygrid-day-bg *, .fc-daygrid-day-frame'),
                td
            ];

            for (const el of candidatos) {
                if (esColorVerde(el.style ? el.style.backgroundColor : '')) return true;
                const comp = window.getComputedStyle(el);
                if (esColorVerde(comp.backgroundColor)) return true;
            }
            return false;
            """,
            fecha_str,
        )
    )


_CHAT_ID_DETECTADO = None
_ULTIMO_UPDATE_ID = None


def telegram_request(metodo, payload=None, timeout=25):
    """Realiza una petición JSON a la API de Telegram Bot."""
    token = TELEGRAM_BOT_TOKEN.strip()
    if not token:
        return {}
    url = f"https://api.telegram.org/bot{token}/{metodo}"
    headers = {"User-Agent": "Mozilla/5.0"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def obtener_chat_id_telegram():
    """Obtiene el chat_id configurado o lo detecta automáticamente desde el último mensaje enviado al bot."""
    global _CHAT_ID_DETECTADO
    if TELEGRAM_CHAT_ID.strip():
        return TELEGRAM_CHAT_ID.strip()
    if _CHAT_ID_DETECTADO:
        return _CHAT_ID_DETECTADO

    try:
        datos = telegram_request("getUpdates", {"timeout": 0}, timeout=10)
        resultados = datos.get("result") or []
        for item in reversed(resultados):
            msg = item.get("message") or item.get("edited_message") or item.get("my_chat_member") or {}
            chat = msg.get("chat") or {}
            if chat.get("id"):
                _CHAT_ID_DETECTADO = str(chat["id"])
                return _CHAT_ID_DETECTADO
    except Exception:
        pass
    return ""


def sincronizar_updates_telegram():
    """Avanza el offset de Telegram para ignorar clics o mensajes viejos anteriores a la pregunta actual."""
    global _ULTIMO_UPDATE_ID
    try:
        params = {"timeout": 0}
        if _ULTIMO_UPDATE_ID is not None:
            params["offset"] = _ULTIMO_UPDATE_ID
        datos = telegram_request("getUpdates", params, timeout=10)
        for item in datos.get("result") or []:
            _ULTIMO_UPDATE_ID = item["update_id"] + 1
    except Exception:
        pass


def enviar_mensaje_telegram(texto_html, botones_inline=None):
    """
    Envía un mensaje HTML a Telegram con teclado de botones inline opcional.
    Devuelve el message_id enviado o None si falla.
    """
    chat_id = obtener_chat_id_telegram()
    if not chat_id:
        print("  [Telegram] No hay chat_id vinculado.")
        return None

    payload = {
        "chat_id": chat_id,
        "text": texto_html,
        "parse_mode": "HTML",
    }
    if botones_inline:
        payload["reply_markup"] = {"inline_keyboard": botones_inline}

    try:
        datos = telegram_request("sendMessage", payload, timeout=15)
        if datos.get("ok"):
            return datos["result"]["message_id"]
        print(f"  [Telegram] Respuesta inesperada al enviar mensaje: {datos}")
    except Exception as e:
        print(f"  [Telegram] Error al enviar mensaje ({e}).")
    return None


def editar_mensaje_telegram(message_id, nuevo_texto_html):
    """Actualiza el texto de un mensaje enviado y retira sus botones para evitar dobles clics."""
    chat_id = obtener_chat_id_telegram()
    if not chat_id or not message_id:
        return
    try:
        telegram_request(
            "editMessageText",
            {
                "chat_id": chat_id,
                "message_id": message_id,
                "text": nuevo_texto_html,
                "parse_mode": "HTML",
            },
            timeout=12,
        )
    except Exception:
        pass


def esperar_boton_telegram(message_id_esperado=None, prefijo=""):
    """
    Espera en bucle hasta que el usuario presione un botón inline en Telegram.
    Devuelve el callback_data del botón presionado.
    """
    global _ULTIMO_UPDATE_ID
    chat_id_esperado = str(obtener_chat_id_telegram())
    print("Esperando respuesta del bot en Telegram...")

    while True:
        try:
            params = {
                "timeout": 15,
                "allowed_updates": ["callback_query", "message"],
            }
            if _ULTIMO_UPDATE_ID is not None:
                params["offset"] = _ULTIMO_UPDATE_ID

            datos = telegram_request("getUpdates", params, timeout=22)
            for item in datos.get("result") or []:
                _ULTIMO_UPDATE_ID = item["update_id"] + 1

                cq = item.get("callback_query")
                if cq:
                    cq_id = cq.get("id")
                    data = cq.get("data") or ""
                    msg = cq.get("message") or {}
                    chat_id = str((msg.get("chat") or {}).get("id") or "")
                    msg_id = msg.get("message_id")

                    # Confirmar recepción del toque en Telegram para quitar el ícono de carga del botón
                    try:
                        telegram_request("answerCallbackQuery", {"callback_query_id": cq_id}, timeout=8)
                    except Exception:
                        pass

                    if chat_id != chat_id_esperado:
                        continue
                    if message_id_esperado and msg_id and msg_id != message_id_esperado:
                        continue
                    if prefijo and not data.startswith(prefijo):
                        continue
                    return data

        except KeyboardInterrupt:
            raise
        except Exception:
            time.sleep(2.0)


def seleccionar_dia_verde_en_calendario(driver, fecha_str):
    """Hace clic real sobre la celda del día disponible en FullCalendar y espera a que carguen horarios."""
    selector_dia = f'.fc-daygrid-body td.fc-day:not(.fc-day-other)[data-date="{fecha_str}"]'
    celdas = driver.find_elements(By.CSS_SELECTOR, selector_dia)
    if not celdas:
        return False

    celda = celdas[0]
    driver.execute_script(
        """
        const td = arguments[0];
        const scroller = td.closest('.fc-scroller');
        if (scroller) {
            scroller.scrollTop = Math.max(0, td.offsetTop - 60);
        }
        td.scrollIntoView({ block: 'center' });
        """,
        celda,
    )
    time.sleep(0.3)

    # FullCalendar detecta dateClick sobre el frame interno o el td mediante eventos reales de ratón
    frames = celda.find_elements(By.CSS_SELECTOR, ".fc-daygrid-day-frame")
    objetivo = frames[0] if frames else celda
    try:
        ActionChains(driver).move_to_element(objetivo).click().perform()
    except Exception:
        click_seguro(driver, objetivo)

    esperar_actualizacion_livewire(driver, espera_inicial=ESPERA_CARGA_CALENDARIO, timeout=15)
    return True


def obtener_horarios_disponibles(driver, fecha_str=""):
    """
    Detecta todos los horarios disponibles mostrados tras seleccionar un día en verde
    (ya sea en un <select>, radios o botones/tarjetas de Livewire) y los etiqueta para su selección.
    """
    script_deteccion = r"""
    // Limpiar marcas previas
    document.querySelectorAll('[data-bot-slot-idx]').forEach(el => el.removeAttribute('data-bot-slot-idx'));
    document.querySelectorAll('[data-bot-select-horario]').forEach(el => el.removeAttribute('data-bot-select-horario'));

    function esVisible(el) {
        if (!el) return false;
        const st = window.getComputedStyle(el);
        if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) return false;
        const r = el.getBoundingClientRect();
        return r.width > 0 && r.height > 0;
    }

    // Detecta horas como "09:00", "9:30", "09:00hrs", "09:00 a.m.", "09:00 - 09:30", "09:00:00"
    const patronHora = /(?:^|\D)([01]?\d|2[0-3]):[0-5]\d(?!\d)/;
    const horarios = [];
    let idx = 0;

    // 1. Buscar en menús desplegables <select> distintos a #modulo
    const selects = Array.from(document.querySelectorAll('select')).filter(
        s => s.id !== 'modulo' && s.name !== 'modulo' && esVisible(s)
    );
    for (const sel of selects) {
        const opcionesValidas = [];
        for (const opt of Array.from(sel.options)) {
            const val = (opt.value || '').trim();
            const txt = (opt.textContent || '').replace(/\s+/g, ' ').trim();
            if (!val || opt.disabled || opt.hidden) continue;
            if (/seleccione|elige|opci[oó]n|sin horario/i.test(txt)) continue;
            opcionesValidas.push({ value: val, texto: txt });
        }
        if (opcionesValidas.length > 0) {
            sel.setAttribute('data-bot-select-horario', '1');
            for (const op of opcionesValidas) {
                horarios.push({
                    idx: idx++,
                    tipo: 'select',
                    value: op.value,
                    texto: op.texto
                });
            }
            return horarios;
        }
    }

    // 2. Buscar en inputs tipo radio (ej. wire:model="horario")
    const radios = Array.from(document.querySelectorAll('input[type="radio"]:not(:disabled)'));
    for (const rad of radios) {
        let contenedor = rad.id ? document.querySelector(`label[for="${CSS.escape(rad.id)}"]`) : null;
        if (!contenedor) contenedor = rad.closest('label') || rad.parentElement;
        if (!esVisible(contenedor) && !esVisible(rad)) continue;

        const txt = ((contenedor ? contenedor.textContent : '') || rad.value || '').replace(/\s+/g, ' ').trim();
        if (patronHora.test(txt) || patronHora.test(rad.value || '')) {
            const target = esVisible(contenedor) ? contenedor : rad;
            target.setAttribute('data-bot-slot-idx', String(idx));
            rad.setAttribute('data-bot-radio-idx', String(idx));
            horarios.push({
                idx: idx++,
                tipo: 'radio',
                value: rad.value || txt,
                texto: txt || rad.value
            });
        }
    }
    if (horarios.length > 0) return horarios;

    // 3. Buscar botones, etiquetas, filas o tarjetas con formato de hora (HH:MM) fuera del calendario
    const todos = Array.from(
        document.querySelectorAll('button, a, label, li, td, div, span')
    );
    const vistos = new Set();
    for (const el of todos) {
        if (el.closest('.fc-view-harness, .fc-header-toolbar, nav, header, footer')) continue;
        if (el.disabled || el.classList.contains('disabled') || el.getAttribute('aria-disabled') === 'true') continue;
        if (!esVisible(el)) continue;

        const txt = (el.textContent || '').replace(/\s+/g, ' ').trim();
        if (!txt || txt.length > 55 || !patronHora.test(txt)) continue;

        // Ignorar contenedores grandes si un elemento hijo más específico ya contiene esa misma hora
        const hijoConHora = Array.from(el.children || []).find(
            h => esVisible(h) && patronHora.test(h.textContent || '')
        );
        if (hijoConHora) continue;

        if (!vistos.has(txt)) {
            vistos.add(txt);
            // Si el texto está en un <span> interior, preferimos hacer clic en su botón/padre interactivo cercano
            const clicable = el.closest('button, a, label, [role="button"]') || el;
            clicable.setAttribute('data-bot-slot-idx', String(idx));
            horarios.push({
                idx: idx++,
                tipo: 'click',
                value: txt,
                texto: txt
            });
        }
    }
    return horarios;
    """

    horarios = driver.execute_script(script_deteccion) or []
    if not horarios and fecha_str:
        # Segundo intento haciendo clic directo sobre el número del día por si el primer clic no disparó Livewire
        enlaces = driver.find_elements(
            By.CSS_SELECTOR,
            f'.fc-daygrid-body td.fc-day:not(.fc-day-other)[data-date="{fecha_str}"] a.fc-daygrid-day-number',
        )
        if enlaces:
            click_seguro(driver, enlaces[0])
        esperar_actualizacion_livewire(driver, espera_inicial=2.5, timeout=12)
        horarios = driver.execute_script(script_deteccion) or []
    return horarios


def seleccionar_horario_y_confirmar_cita(driver, slot):
    """
    Selecciona en la página el horario elegido desde Telegram, marca casillas requeridas
    si existen y presiona el botón de Agendar / Confirmar cita.
    """
    tipo = slot.get("tipo")
    idx = slot.get("idx")
    valor = slot.get("value", "")

    # 1. Seleccionar el horario
    if tipo == "select":
        sel = driver.find_element(By.CSS_SELECTOR, 'select[data-bot-select-horario="1"]')
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", sel)
        try:
            Select(sel).select_by_value(valor)
        except Exception:
            driver.execute_script(
                """
                const s = arguments[0];
                s.value = arguments[1];
                s.dispatchEvent(new Event('input', { bubbles: true }));
                s.dispatchEvent(new Event('change', { bubbles: true }));
                """,
                sel,
                valor,
            )
    elif tipo == "radio":
        elementos = driver.find_elements(By.CSS_SELECTOR, f'[data-bot-slot-idx="{idx}"]')
        if elementos:
            click_seguro(driver, elementos[0])
        radios = driver.find_elements(By.CSS_SELECTOR, f'input[data-bot-radio-idx="{idx}"]')
        if radios:
            driver.execute_script(
                """
                const r = arguments[0];
                if (!r.checked) r.click();
                r.dispatchEvent(new Event('input', { bubbles: true }));
                r.dispatchEvent(new Event('change', { bubbles: true }));
                """,
                radios[0],
            )
    else:
        elementos = driver.find_elements(By.CSS_SELECTOR, f'[data-bot-slot-idx="{idx}"]')
        if elementos:
            click_seguro(driver, elementos[0])

    esperar_actualizacion_livewire(driver, espera_inicial=2.0, timeout=15)

    # 2. Marcar posibles casillas de aceptación / aviso de privacidad visibles no marcadas
    driver.execute_script(
        """
        const checks = document.querySelectorAll('input[type="checkbox"]:not(:checked):not(:disabled)');
        for (const ch of checks) {
            const st = window.getComputedStyle(ch);
            if (st.display !== 'none' && st.visibility !== 'hidden') {
                ch.click();
                ch.dispatchEvent(new Event('change', { bubbles: true }));
            }
        }
        """
    )
    time.sleep(0.4)

    # 3. Buscar y presionar el botón principal para Agendar / Confirmar la cita
    script_buscar_confirmar = r"""
    function esVisible(el) {
        if (!el) return false;
        const st = window.getComputedStyle(el);
        if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity) === 0) return false;
        const r = el.getBoundingClientRect();
        return r.width > 0 && r.height > 0;
    }

    const botones = Array.from(document.querySelectorAll('button, input[type="submit"], a[wire\\:click]'));
    let mejor = null;
    let mejorPuntaje = 0;

    for (const b of botones) {
        if (b.closest('.fc-header-toolbar, .fc-view-harness')) continue;
        if (b.disabled || b.getAttribute('aria-disabled') === 'true') continue;
        if (!esVisible(b)) continue;

        const txt = ((b.textContent || b.value || '') + ' ' + (b.getAttribute('wire:click') || ''))
            .replace(/\s+/g, ' ')
            .trim()
            .toLowerCase();

        if (!txt) continue;
        if (/cancelar|cerrar|regresar|volver|anterior|limpiar|validar informaci/i.test(txt)) continue;

        let puntaje = 0;
        if (/agendar cita|confirmar cita|generar cita|confirmar y agendar/.test(txt)) puntaje = 100;
        else if (/\b(agendar|confirmar|finalizar|reservar)\b/.test(txt)) puntaje = 85;
        else if (/\b(guardar|aceptar|continuar|registrar|siguiente)\b/.test(txt)) puntaje = 60;
        else if (b.type === 'submit') puntaje = 40;

        if (puntaje > mejorPuntaje) {
            mejorPuntaje = puntaje;
            mejor = b;
        }
    }

    if (mejor) {
        mejor.setAttribute('data-bot-btn-confirmar', '1');
        return (mejor.textContent || mejor.value || 'Confirmar').replace(/\s+/g, ' ').trim();
    }
    return '';
    """

    driver.execute_script(
        "document.querySelectorAll('[data-bot-btn-confirmar]').forEach(e => e.removeAttribute('data-bot-btn-confirmar'));"
    )
    texto_boton = driver.execute_script(script_buscar_confirmar)
    if texto_boton:
        print(f"  [Agendando] Presionando botón '{texto_boton}'...")
        btns = driver.find_elements(By.CSS_SELECTOR, '[data-bot-btn-confirmar="1"]')
        if btns:
            click_seguro(driver, btns[0])
        esperar_actualizacion_livewire(driver, espera_inicial=2.8, timeout=18)

        # 4. Revisar si apareció un segundo modal de confirmación (ej. "¿Confirmas los datos de tu cita?")
        driver.execute_script(
            "document.querySelectorAll('[data-bot-btn-confirmar]').forEach(e => e.removeAttribute('data-bot-btn-confirmar'));"
        )
        btn_modal_swal = [
            b for b in driver.find_elements(By.CSS_SELECTOR, "button.swal2-confirm") if b.is_displayed()
        ]
        if btn_modal_swal:
            print("  [Agendando] Confirmando cuadro de diálogo final...")
            click_seguro(driver, btn_modal_swal[0])
            esperar_actualizacion_livewire(driver, espera_inicial=3.0, timeout=18)
        else:
            segundo_boton = driver.execute_script(
                r"""
                const modales = document.querySelectorAll('[role="dialog"], .modal, .swal2-popup');
                for (const m of modales) {
                    const st = window.getComputedStyle(m);
                    if (st.display === 'none' || st.visibility === 'hidden') continue;
                    const btns = m.querySelectorAll('button');
                    for (const b of btns) {
                        const t = (b.textContent || '').trim().toLowerCase();
                        if (/\b(s[ií]|confirmar|aceptar|agendar)\b/.test(t) && !/cancelar|no|cerrar/.test(t)) {
                            b.setAttribute('data-bot-btn-confirmar', '1');
                            return t;
                        }
                    }
                }
                return '';
                """
            )
            if segundo_boton:
                btns2 = driver.find_elements(By.CSS_SELECTOR, '[data-bot-btn-confirmar="1"]')
                if btns2:
                    print(f"  [Agendando] Confirmando diálogo ('{segundo_boton}')...")
                    click_seguro(driver, btns2[0])
                    esperar_actualizacion_livewire(driver, espera_inicial=3.0, timeout=18)
        return True

    return False


def gestionar_cita_por_telegram(driver, mod_nombre, fecha_str, etiqueta_dia):
    """
    Flujo directo en un solo paso desde Telegram:
      1) Al detectar día en verde, abre el día de inmediato y obtiene sus horarios disponibles.
      2) Envía un único mensaje con la sede, la fecha, los botones de horarios y el botón [Seguir buscando].
      3) Si eliges un horario -> agenda la cita y responde 'Se agendó correctamente'.
      4) Si eliges 'Seguir buscando' -> retira los botones, avisa 'Se seguirá buscando' y continúa el monitoreo.
    """
    try:
        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    except Exception:
        pass

    print("\n" + "=" * 70)
    print("¡CITA DISPONIBLE ENCONTRADA (DÍA EN VERDE)!")
    print(f"  Módulo / Sede : {mod_nombre}")
    print(f"  Fecha         : {etiqueta_dia} ({fecha_str})")
    print("  Consultando horarios disponibles en la página...")
    print("=" * 70)

    sincronizar_updates_telegram()

    seleccionar_dia_verde_en_calendario(driver, fecha_str)
    horarios = obtener_horarios_disponibles(driver, fecha_str=fecha_str)

    if not horarios:
        print("  [Aviso] No se detectaron horarios seleccionables para ese día.")
        texto_sin_hora = (
            f"⚠️ Se detectó en verde <b>{html.escape(etiqueta_dia)}</b> "
            f"en <b>{html.escape(mod_nombre)}</b>, pero no mostró horarios disponibles "
            f"(puede haberse ocupado recién).\n\n¿Qué deseas hacer?"
        )
        msg_sin_hora = enviar_mensaje_telegram(
            texto_sin_hora,
            botones_inline=[
                [{"text": "🔄 Seguir buscando", "callback_data": "sinhora:seguir"}],
                [{"text": "🛑 Detener programa", "callback_data": "sinhora:parar"}],
            ],
        )
        acc = esperar_boton_telegram(message_id_esperado=msg_sin_hora, prefijo="sinhora:")
        if acc == "sinhora:parar":
            editar_mensaje_telegram(msg_sin_hora, f"{texto_sin_hora}\n\n🛑 <i>Programa detenido.</i>")
            enviar_mensaje_telegram("🛑 Programa finalizado.")
            print("\nPrograma finalizado desde Telegram. El navegador permanece abierto.")
            return True

        editar_mensaje_telegram(msg_sin_hora, f"{texto_sin_hora}\n\n🔄 <i>Se seguirá buscando.</i>")
        enviar_mensaje_telegram("🔄 Se seguirá buscando...")
        print("Reanudando búsqueda...\n")
        return False

    # Armar cuadrícula de botones con los horarios desde el primer mensaje (2 por fila)
    filas_botones = []
    fila_actual = []
    for slot in horarios[:60]:
        fila_actual.append(
            {
                "text": f"🕒 {slot['texto'][:24]}",
                "callback_data": f"hora:{slot['idx']}",
            }
        )
        if len(fila_actual) == 2:
            filas_botones.append(fila_actual)
            fila_actual = []
    if fila_actual:
        filas_botones.append(fila_actual)

    filas_botones.append([{"text": "🔄 Seguir buscando", "callback_data": "hora:seguir"}])

    texto_horarios = (
        f"🚨 <b>¡CITA SEMOVI DISPONIBLE!</b> 🚨\n\n"
        f"📍 <b>Sede:</b> {html.escape(mod_nombre)}\n"
        f"📅 <b>Fecha:</b> {html.escape(etiqueta_dia)} (<code>{html.escape(fecha_str)}</code>)\n"
        f"🕒 <b>Horarios disponibles ({len(horarios)}):</b>\n\n"
        f"Selecciona un horario para agendar tu cita o presiona <b>Seguir buscando</b>:"
    )
    msg_horarios_id = enviar_mensaje_telegram(texto_horarios, botones_inline=filas_botones)
    eleccion_hora = esperar_boton_telegram(message_id_esperado=msg_horarios_id, prefijo="hora:")

    if eleccion_hora == "hora:seguir":
        editar_mensaje_telegram(
            msg_horarios_id,
            f"{texto_horarios}\n\n🔄 <i>Descartada. Se seguirá buscando...</i>",
        )
        enviar_mensaje_telegram("🔄 Se seguirá buscando...")
        print("Respuesta en Telegram: Seguir buscando -> Reanudando monitoreo...\n")
        return False

    idx_elegido = int(eleccion_hora.split(":")[1])
    slot_elegido = next((h for h in horarios if h["idx"] == idx_elegido), horarios[0])

    editar_mensaje_telegram(
        msg_horarios_id,
        f"⏳ <b>Agendando cita...</b>\n"
        f"📍 {html.escape(mod_nombre)}\n"
        f"📅 {html.escape(etiqueta_dia)}\n"
        f"🕒 Horario seleccionado: <b>{html.escape(slot_elegido['texto'])}</b>",
    )
    print(f"Horario seleccionado en Telegram: {slot_elegido['texto']} -> Confirmando cita...")

    exito_click = seleccionar_horario_y_confirmar_cita(driver, slot_elegido)
    time.sleep(2.0)

    if exito_click:
        enviar_mensaje_telegram(
            f"✅ <b>Se agendó correctamente</b>\n\n"
            f"📍 <b>Sede:</b> {html.escape(mod_nombre)}\n"
            f"📅 <b>Fecha:</b> {html.escape(etiqueta_dia)}\n"
            f"🕒 <b>Horario:</b> {html.escape(slot_elegido['texto'])}"
        )
        print("\n¡Se agendó correctamente! Finalizando el programa (Chrome permanece abierto).")
        return True

    texto_sin_btn = (
        f"⚠️ Se seleccionó el horario <b>{html.escape(slot_elegido['texto'])}</b>, "
        f"pero no se encontró el botón final para confirmar automáticamente. ¿Qué deseas hacer?"
    )
    msg_fin_id = enviar_mensaje_telegram(
        texto_sin_btn,
        botones_inline=[
            [{"text": "🛑 Detener programa (confirmar en PC)", "callback_data": "fin:si"}],
            [{"text": "🔄 Seguir buscando", "callback_data": "fin:no"}],
        ],
    )
    decision_fin = esperar_boton_telegram(message_id_esperado=msg_fin_id, prefijo="fin:")
    if decision_fin == "fin:si":
        editar_mensaje_telegram(msg_fin_id, f"{texto_sin_btn}\n\n🛑 <i>Programa detenido.</i>")
        enviar_mensaje_telegram("🛑 Programa finalizado.")
        print("\nPrograma finalizado desde Telegram (Chrome permanece abierto).")
        return True

    editar_mensaje_telegram(msg_fin_id, f"{texto_sin_btn}\n\n🔄 <i>Se seguirá buscando.</i>")
    enviar_mensaje_telegram("🔄 Se seguirá buscando...")
    print("\nReanudando monitoreo por indicación desde Telegram...\n")
    return False


def recuperar_estado_tras_pausa(driver, mod_val, mes_objetivo):
    """
    Limpia cualquier ventana emergente/modal abierta durante la pausa manual y garantiza
    que el selector #modulo y el calendario vuelvan a estar listos en el módulo y mes actuales.
    """
    # 1. Descartar alertas nativas del navegador si existieran
    try:
        driver.switch_to.alert.dismiss()
    except Exception:
        pass

    # 2. Enviar tecla Escape y cerrar posibles modales/popups (ej. selección de horario o avisos)
    try:
        ActionChains(driver).send_keys(Keys.ESCAPE).perform()
        time.sleep(0.3)
        botones_cerrar = driver.find_elements(
            By.XPATH,
            "//button[contains(@class, 'swal2-close') or contains(@class, 'swal2-cancel') "
            "or normalize-space(.)='Cerrar' or normalize-space(.)='Cancelar']",
        )
        for btn in botones_cerrar:
            if btn.is_displayed():
                click_seguro(driver, btn)
                time.sleep(0.4)
    except Exception:
        pass

    # 3. Verificar si #modulo y el calendario siguen visibles; si cambiaste de pantalla, reingresar
    modulos_visibles = [el for el in driver.find_elements(By.ID, "modulo") if el.is_displayed()]
    calendario_visible = driver.find_elements(By.CSS_SELECTOR, ".fc-daygrid-body td.fc-day")

    if not modulos_visibles or not calendario_visible:
        print("   [Recuperación] Regresando a la pantalla de selección de módulos...")
        iniciar_sesion_y_navegar(driver, WebDriverWait(driver, 30))

    seleccionar_modulo(driver, mod_val)
    return ir_a_mes(driver, mes_objetivo)


def revisar_mes_en_modulo(driver, mod_val, mod_nombre, mes_objetivo, nombre_mes):
    """
    Recorre cada día del mes indicado para el módulo actual.
    Devuelve True si el usuario decidió finalizar el programa ('si'), o False para continuar.
    """
    if not ir_a_mes(driver, mes_objetivo):
        return False

    fechas = obtener_fechas_candidatas_mes(driver, mes_objetivo)
    for fecha_str in fechas:
        if dia_esta_en_verde(driver, fecha_str):
            # Centrar el día en pantalla SIN hacer clic automático para no abrir modales encima del calendario
            selector_dia = f'.fc-daygrid-body td.fc-day:not(.fc-day-other)[data-date="{fecha_str}"]'
            celdas_dia = driver.find_elements(By.CSS_SELECTOR, selector_dia)
            etiqueta_dia = fecha_str
            if celdas_dia:
                enlaces_num = celdas_dia[0].find_elements(By.CSS_SELECTOR, "a.fc-daygrid-day-number")
                if enlaces_num:
                    etiqueta_dia = enlaces_num[0].get_attribute("aria-label") or fecha_str
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", celdas_dia[0])

            finalizar = gestionar_cita_por_telegram(driver, mod_nombre, fecha_str, etiqueta_dia)
            if finalizar:
                return True

            # Si desde Telegram se eligió seguir buscando, restauramos el estado limpio de la página
            if not recuperar_estado_tras_pausa(driver, mod_val, mes_objetivo):
                return False

    print(f"   - {nombre_mes}: sin disponibilidad.")
    return False


def monitorear_citas(driver):
    """Bucle principal que recorre todos los módulos revisando Noviembre y Diciembre."""
    modulos = obtener_lista_modulos(driver)
    if not modulos:
        print("No se encontraron módulos en el selector #modulo.")
        return

    print(f"Se detectaron {len(modulos)} módulos para monitorear.")
    ciclo = 1

    while True:
        hora_ciclo = datetime.datetime.now().strftime("%H:%M:%S")
        print(f"\n--- Iniciando ciclo #{ciclo} ({hora_ciclo}) ---")

        for idx, (mod_val, mod_nombre) in enumerate(modulos, start=1):
            try:
                print(f"[{idx}/{len(modulos)}] Revisando: {mod_nombre}")
                seleccionar_modulo(driver, mod_val)

                # 1. Revisar Noviembre
                if revisar_mes_en_modulo(driver, mod_val, mod_nombre, 11, "Noviembre"):
                    return

                # 2. Avanzar a Diciembre y revisar todos sus días
                if revisar_mes_en_modulo(driver, mod_val, mod_nombre, 12, "Diciembre"):
                    return

                time.sleep(PAUSA_ENTRE_MODULOS)

            except (NoSuchWindowException, InvalidSessionIdException):
                print("\n[Aviso] La ventana del navegador se cerró. Finalizando monitoreo.")
                return
            except WebDriverException as e:
                print(f"   [Aviso] Recuperando tras actualización de página ({type(e).__name__})...")
                time.sleep(1.5)
                try:
                    recuperar_estado_tras_pausa(driver, mod_val, 11)
                except Exception:
                    pass
                continue

        ciclo += 1
        time.sleep(PAUSA_ENTRE_CICLOS)


def main():
    if "--probar-telegram" in sys.argv:
        print("Enviando mensaje con botones interactivos de prueba a Telegram...")
        sincronizar_updates_telegram()
        mid = enviar_mensaje_telegram(
            "🤖 <b>Prueba interactiva de Citas SEMOVI</b>\n\nPresiona un botón abajo para comprobar la conexión con el script:",
            botones_inline=[
                [
                    {"text": "✅ Sí funciona", "callback_data": "test:ok"},
                    {"text": "❌ Cancelar prueba", "callback_data": "test:cancel"},
                ]
            ],
        )
        resp = esperar_boton_telegram(message_id_esperado=mid, prefijo="test:")
        editar_mensaje_telegram(mid, f"✅ ¡Respuesta recibida en el script correctamente! (<code>{resp}</code>)")
        print(f"¡Prueba exitosa! El script recibió el botón: {resp}")
        return

    if TELEGRAM_BOT_TOKEN.strip():
        cid = obtener_chat_id_telegram()
        if cid:
            print(f"[Telegram] Bot vinculado correctamente con tu chat (chat_id: {cid}).")
        else:
            print("[Telegram] AVISO: Envíale un mensaje (ej. 'hola') a tu bot en Telegram para vincular tu chat.")

    if not CORREO.strip() or not CONTRASENA.strip() or not LINEA_CAPTURA.strip():
        print("ATENCIÓN: Debes asignar tus datos en las variables al inicio de script-cita.py:")
        print("  - CORREO")
        print("  - CONTRASENA")
        print("  - LINEA_CAPTURA")
        sys.exit(1)

    chrome_options = Options()
    # detach=True mantiene Chrome abierto cuando finaliza el script para que puedas terminar tu cita manualmente
    chrome_options.add_experimental_option("detach", True)
    chrome_options.add_argument("--start-maximized")
    chrome_options.add_argument("--disable-notifications")

    driver = webdriver.Chrome(options=chrome_options)
    wait = WebDriverWait(driver, 30)

    try:
        iniciar_sesion_y_navegar(driver, wait)
        monitorear_citas(driver)
    except KeyboardInterrupt:
        print("\nMonitoreo detenido manualmente por el usuario (Ctrl+C).")


if __name__ == "__main__":
    main()
