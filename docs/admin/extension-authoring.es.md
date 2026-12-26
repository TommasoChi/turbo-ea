# Crear su propia extensión

Utilice un paquete interno firmado para añadir funciones a esta instancia. El acceso a la Tienda y a la Comunidad está desactivado por defecto. Las extensiones con código de backend se ejecutan dentro del proceso de la aplicación. Revise el código fuente y los permisos solicitados antes de confiar en el firmante.

## Preparar un paquete interno

Parta del [proyecto de ejemplo](https://github.com/TommasoChi/turbo-ea/tree/main/examples/extensions/local-hello). Elija un identificador nuevo que empiece por `local-`. Conserve el identificador y la clave de firma para futuras actualizaciones. No cambie el nombre de un paquete instalado ni reutilice el identificador de otro editor.

Ejecute estos comandos desde la raíz del repositorio en un entorno de desarrollo aislado. El ejemplo utiliza Python 3.12 y el paquete `cryptography`.

```bash
python scripts/extension-tools/teax.py keygen
```

Genere el par de claves una sola vez. Guarde la clave privada en un archivo seguro fuera del repositorio. Registre solo la clave pública en `EXTENSION_LOCAL_PUBLIC_KEYS` en el backend de pruebas. Nunca incluya una clave privada en una imagen, un paquete, una captura de pantalla o un commit.

## Comprobar, compilar y firmar

Asigne a `SIGNING_KEY_FILE` la ruta del archivo que contiene la clave privada. Si trabaja con una copia del ejemplo, ajuste el directorio de origen y el nombre del archivo de salida.

```bash
SRC=examples/extensions/local-hello
python scripts/extension-tools/teax.py lint "$SRC"
python -m pip wheel --no-deps -w "$SRC/wheels" "$SRC/backend"
python scripts/extension-tools/teax.py pack "$SRC" --key-file "$SIGNING_KEY_FILE" --out local-hello-1.0.0.teax
```

## Instalar y probar

1. En la instancia aislada, abra **Admin → Extensiones → Instaladas**. Seleccione el archivo firmado y examine la vista previa.
2. Compruebe el identificador, la versión, los permisos y los cambios en los datos existentes antes de instalar el paquete. Si contiene código de backend, reinicie solo el backend de pruebas.
3. Conceda el permiso `ext.local-hello.view` a un rol de prueba. Compruebe la página con y sin ese permiso. En las actualizaciones, confirme que la configuración y los datos existentes se conservan intactos.

Consulte [Confianza e instalación](extensions.md#self-built-extensions) y la [referencia para desarrolladores](https://github.com/TommasoChi/turbo-ea/blob/main/scripts/extension-tools/AUTHORING.md) para obtener información sobre el manifiesto, el SDK de backend 1.23, el SDK de interfaz de usuario 1.48, los puentes de API y la solución de problemas.

## Publicar en la biblioteca de la comunidad {: #publishing-to-the-community-library }

La publicación es opcional e independiente de la instalación interna. La biblioteca pública ofrece cada versión 48 horas después de su aceptación. Un administrador debe habilitar el catálogo de forma explícita. Un paquete de datos solo puede añadir datos permitidos. Para utilizar el código de un editor, debe indicar por separado que confía en ese editor. Consulte [Biblioteca de la comunidad](extensions.md#community-library).

Firma las extensiones completas con tu propia clave. El identificador `local-<publisher>--<name>` vincula el paquete con su editor. Pide al operador que registre `<publisher>=<key>` en `EXTENSION_LOCAL_PUBLIC_KEYS` o, si se permiten autorizaciones desde la página, comparte tu huella por un canal independiente. El administrador la comprueba antes de [confiar en el editor](extensions.md#trusting-a-publisher). La autorización y la instalación requieren decisiones separadas.

Si falla la verificación de la firma, comprueba la configuración de Community, la clave y la huella. La retirada puede impedir la distribución desde el catálogo. Retirar la confianza impide nuevas instalaciones y actualizaciones con esa clave. Al reiniciarse, el backend vuelve a verificar las firmas y conserva los datos de las extensiones que no puede cargar.
