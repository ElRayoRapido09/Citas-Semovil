<div align="center">

# 🚗 Monitor y Agendador de Citas SEMOVI CDMX

**Automatización con Selenium + Bot interactivo de Telegram para encontrar y agendar citas de Licencia Tipo A Permanente**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Selenium](https://img.shields.io/badge/Selenium-4.x-43B02A?style=for-the-badge&logo=selenium&logoColor=white)
![Telegram Bot](https://img.shields.io/badge/Telegram-Bot_API-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)
![Platform](https://img.shields.io/badge/Plataforma-Windows-0078D6?style=for-the-badge&logo=windows&logoColor=white)

</div>

---

## 📋 Descripción

Este programa automatiza de principio a fin el monitoreo de citas disponibles (**días en color verde**) para el trámite de **Expedición de Licencia Tipo A Permanente** en el portal oficial de **SEMOVI CDMX**.

Cuando detecta disponibilidad en alguna sede, te envía al instante una alerta a **Telegram** mostrando el módulo, la fecha y **botones interactivos con cada horario disponible** para que puedas agendar tu cita con un solo toque desde tu celular o continuar buscando en otras sedes.

### ✨ Características principales
- 🔐 **Inicio de sesión automático** en **Llave CDMX** y validación de tu línea de captura.
- 🏢 **Recorrido continuo por todas las sedes** habilitadas revisando los calendarios de **Noviembre y Diciembre**.
- 🟢 **Detección inteligente de disponibilidad**, filtrando únicamente días activos en color verde.
- 🤖 **Control 100% desde Telegram:** elige el horario para confirmar automáticamente tu cita o presiona **Seguir buscando** sin necesidad de estar frente a la computadora.
- 🖥️ **Navegador persistente:** al finalizar, deja la ventana de Google Chrome abierta para que descargues tu acuse oficial.

---

## 🔄 ¿Cómo funciona?

```mermaid
flowchart LR
    A["🔐 Inicia sesión en Llave CDMX"] --> B["🧾 Valida Línea de Captura"]
    B --> C["🏢 Recorre sedes y calendarios"]
    C --> D{"🟢 ¿Día en verde?"}
    D -- No --> C
    D -- Sí --> E["📲 Envía horarios a Telegram"]
    E -- "Tocas un horario" --> F["✅ Agenda cita y avisa éxito"]
    E -- "Seguir buscando" --> C
```

---

## 🛠️ 1. Requisitos e Instalación (Windows)

Para ejecutar el programa únicamente necesitas tener instaladas estas herramientas:

### A) Google Chrome (actualizado)
- Descárgalo en [google.com/chrome](https://www.google.com/chrome/).
- **Nota:** No necesitas descargar `chromedriver.exe` manualmente; Selenium detecta tu versión de Chrome y lo configura de forma automática.

### B) Python 3 (versión 3.10 o superior)
- Descárgalo en [python.org/downloads](https://www.python.org/downloads/).

> [!IMPORTANT]
> Al abrir el instalador de Python en Windows, asegúrate de marcar la casilla inferior **`Add python.exe to PATH`** antes de hacer clic en **Install Now**.

### C) Entorno virtual (`venv`) y dependencias *(Recomendado)*
Se recomienda crear un entorno virtual dentro de la carpeta del proyecto e instalar ahí las dependencias para mantener limpio el Python de tu sistema:

1. Abre una terminal (**PowerShell** o **CMD**) dentro de la carpeta del repositorio y crea el entorno virtual:
   ```powershell
   python -m venv .venv
   ```

2. Activa el entorno virtual según la terminal que estés utilizando:
   - **En PowerShell:**
     ```powershell
     .\.venv\Scripts\Activate.ps1
     ```
     *(Si PowerShell muestra un aviso de permisos al ejecutar scripts, corre primero este comando y vuelve a activarlo):*
     ```powershell
     Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
     ```
   - **En Símbolo del sistema (CMD):**
     ```bat
     .venv\Scripts\activate
     ```

3. Una vez activo el entorno (verás `(.venv)` al inicio de tu línea de comandos), instala **Selenium**:
   ```powershell
   pip install selenium
   ```
   *(El resto de módulos utilizados —`json`, `urllib`, `time`, `datetime` y `winsound`— ya vienen incluidos por defecto en Python para Windows).*

---

## 🤖 2. Cómo Crear y Configurar tu Bot de Telegram

### Paso 1: Crear el bot con `@BotFather`
1. Abre **Telegram** (en tu celular o PC) y busca **`@BotFather`** *(verifica que tenga la palomita oficial de verificación)*.
2. Presiona **Iniciar** (`/start`) y envía el comando:
   ```text
   /newbot
   ```
3. Escribe un **nombre visible** para tu bot, por ejemplo:
   ```text
   Monitor Citas SEMOVI
   ```
4. Escribe un **nombre de usuario único** que termine obligatoriamente en `bot` (sin espacios), por ejemplo:
   ```text
   CitasSemovi_bot
   ```
5. `@BotFather` te responderá con el **Token HTTP API** de tu bot (similar a `1234567890:AAHxyz1234567890abcdefghijklmnop`). Cópialo para colocarlo en `TELEGRAM_BOT_TOKEN`.

### Paso 2: Activar el chat y obtener tu `TELEGRAM_CHAT_ID`
1. En el mensaje que te dio `@BotFather`, toca el enlace hacia tu nuevo bot (ej. `t.me/CitasSemovi_bot`).
2. Presiona **Iniciar (Start)** y envíale un mensaje cualquiera, por ejemplo: `hola` *(indispensable para autorizar al bot a enviarte mensajes)*.
3. Para conocer tu ID numérico de usuario:
   - Busca en Telegram el bot **`@userinfobot`** y presiona **Iniciar**.
   - Te responderá con tu número **`Id`** (por ejemplo: `123456789`). Cópialo para colocarlo en `TELEGRAM_CHAT_ID` *(o bien, si dejas `TELEGRAM_CHAT_ID = ""` vacío después de haberle escrito `hola` a tu bot, el script lo detectará automáticamente)*.

### Paso 3: Probar la conexión con Telegram
Con tu entorno virtual activo y tus datos de Telegram configurados en `script-cita.py`, ejecuta:

```powershell
python script-cita.py --probar-telegram
```

Recibirás un mensaje en Telegram con dos botones de prueba (`✅ Sí funciona` y `❌ Cancelar prueba`). Al presionar cualquiera de los dos, la consola confirmará que la comunicación funciona correctamente.

---

## ⚙️ 3. Configuración de Variables en `script-cita.py`

Abre el archivo `script-cita.py` en tu editor de código (como VS Code o Bloc de notas) y completa las variables en las **líneas 30 a 46** (todos los textos deben ir entre comillas `""`):

```python
# DATOS DEL USUARIO
CORREO = "tu_correo@ejemplo.com"
CONTRASENA = "TuContrasenaDeLlaveCDMX"
LINEA_CAPTURA = "03AE000000000XXXXXXX"

# NOTIFICACIÓN TELEGRAM
TELEGRAM_BOT_TOKEN = "1234567890:AAHxyz1234567890abcdefghijklmnop"
TELEGRAM_CHAT_ID = "123456789"
```

### Variables obligatorias

| Variable | Descripción |
| :--- | :--- |
| `CORREO` | Correo electrónico o teléfono registrado en tu cuenta de **Llave CDMX**. |
| `CONTRASENA` | Contraseña exacta de tu cuenta de **Llave CDMX**. |
| `LINEA_CAPTURA` | Línea de captura pagada ante Tesorería CDMX para Licencia Tipo A Permanente. |
| `TELEGRAM_BOT_TOKEN` | Token entregado por `@BotFather` al crear tu bot. |
| `TELEGRAM_CHAT_ID` | Tu ID numérico de Telegram obtenido en `@userinfobot` *(o `""` para autodetección)*. |

### Parámetros opcionales de tiempos

| Variable | Valor por defecto | Descripción |
| :--- | :---: | :--- |
| `ESPERA_CARGA_CALENDARIO` | `3.0` | Segundos de espera tras seleccionar cada módulo para cargar su calendario. **Se recomienda mantener al menos `3.0`** (o `4.0` en conexiones lentas) debido al tiempo de respuesta del portal. |
| `PAUSA_ENTRE_MODULOS` | `0.5` | Segundos de espera adicional antes de cambiar a la siguiente sede. |
| `PAUSA_ENTRE_CICLOS` | `1.0` | Segundos de pausa al terminar todas las sedes antes de reiniciar el recorrido. |

> [!CAUTION]
> **Seguridad:** Nunca subas ni hagas `git commit` de `script-cita.py` con tu correo, contraseña, línea de captura o token reales escritos en el archivo.

---

## 🚀 4. Ejecución y Uso

1. Abre una terminal dentro de la carpeta del proyecto y **activa tu entorno virtual**:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
   *(o `.venv\Scripts\activate` si usas CMD).*

2. Inicia el monitoreo ejecutando:
   ```powershell
   python script-cita.py
   ```

3. **Comportamiento durante el monitoreo:**
   - Se abrirá automáticamente una ventana de **Google Chrome**, iniciará sesión en Llave CDMX, validará tu línea de captura y empezará a recorrer cada módulo.
   - **No cierres la ventana de Chrome** *(puedes minimizarla o dejarla en segundo plano mientras usas tu PC)*.
   - En cuanto aparezca un **día disponible en verde**:
     - 🔔 Sonará una alerta y recibirás un mensaje en **Telegram** con la sede, la fecha y un botón por cada horario disponible.
     - 🕒 **Si presionas un horario:** el script seleccionará la hora, confirmará tu cita automáticamente, te enviará el mensaje `✅ Se agendó correctamente` y finalizará dejando Chrome abierto para que descargues tu comprobante.
     - 🔄 **Si presionas `Seguir buscando`:** ignorará esa fecha y continuará revisando las demás sedes donde se había quedado.
   - Para detener el programa manualmente en cualquier momento desde la terminal, presiona **`Ctrl + C`**.
