# Transferencia de workspace

La Transferencia de workspace (**Administración → Configuración → Migración → Transferencia de workspace**) traslada contenido entre instancias de Turbo EA. Úsela para promover un workspace de Pruebas a Producción conservando las conexiones y los ajustes de acceso a informes y vistas propios de cada entorno.

![Transferencia de workspace](../assets/img/es/58_transferencia_espacio_trabajo.png)

## Qué se transfiere y qué permanece local {#what-moves-and-what-stays-local}

| Área | Se transfiere en el ZIP | Permanece en cada entorno |
|---|---|---|
| Datos del workspace | Tipos de ficha, fichas, relaciones, costes, licencias, diagramas, paneles, datos de módulos compatibles y archivos adjuntos | Favoritos de fichas y diagramas, registro de auditoría e historial de KPI |
| Informes guardados y vistas del inventario | Contenido y referencia al propietario de elementos públicos o compartidos. Las nuevas copias son privadas, con OData desactivado. | Elementos privados, visibilidad, destinatarios, permisos de edición, elección de vista predeterminada y publicación OData |
| Usuarios | Correo electrónico, nombre visible y rol para vincular propiedad y asignaciones | Contraseñas e identidades SSO |
| Preferencias del workspace | Moneda, calendario fiscal, formato de fecha, marca, idiomas habilitados, tipos de sugerencias de IA y ajuste de análisis de cartera | SSO y asignaciones de roles, correo, proveedor de IA, MCP, registro autónomo y conexiones y asignaciones de ServiceNow |
| Operaciones locales | — | Credenciales, secretos de extensiones, indicadores de tareas programadas y avisos de actualizaciones y extensiones |

Las exportaciones de Admin y Ops aplican la misma política. Si un informe o vista ya existe en el destino, se conserva su acceso local. Los ZIP antiguos siguen las mismas exclusiones al importarse. Para una recuperación completa siga el [procedimiento de copia de seguridad](operations.md#copias-de-seguridad).

[Diagrama de transferencia de workspace](../superpowers/specs/2026-12-11-workspace-transfer-local-data-design.md#what-travels)


## Qué se incluye

El paquete ZIP contiene un libro de Excel con una hoja por dominio y una carpeta `assets/` para archivos como adjuntos y diagramas:

- **Metamodelo** — tipos de tarjeta y tipos de relación, incluidos todos los campos personalizados, subtipos, secciones y traducciones.
- **Configuración** — roles, roles de partes interesadas por tipo, grupos de etiquetas y etiquetas, campos calculados, principios de EA y regulaciones de cumplimiento.
- **Ajustes del espacio de trabajo** — moneda, formato de fecha, imagen de inicio de sesión, idiomas habilitados, tipos de ficha que ofrecen sugerencias de IA y activación de los análisis de cartera.
- **Usuarios** — correo electrónico, nombre para mostrar, rol e indicador de actividad (se usan para revincular la propiedad y las asignaciones en el destino). Sin contraseñas ni identidades SSO.
- **Partidas de coste** — el catálogo de partidas de coste (claves, etiquetas, traducciones, indicador de archivado) y las partidas de coste de cada Aplicación o Componente de TI por año fiscal.
- **Métricas y tipos de licencia** — las hojas `LicenseMetrics` y `LicenseTypes` (los tipos de cada métrica), y las cantidades de licencias de cada Aplicación o Componente de TI por año fiscal en `CardLicenses`. Un paquete escrito antes de que existieran las métricas de licencia se convierte al importar: las métricas y la métrica de cada tipo se deducen de los datos de las fichas del paquete, y el antiguo campo *Modelo de licencias* se descarta. Un paquete con las hojas nuevas importado en una instancia más antigua no se rechaza, pero la instancia más antigua las ignora.
- **Inventario** — cada tarjeta (con su jerarquía, ciclo de vida y atributos), etiquetas de tarjeta y relaciones.
- **Contexto de tarjeta** — partes interesadas, enlaces a documentos, comentarios, tareas pendientes y archivos adjuntos.
- **Datos de módulos** — BPM (diagramas de procesos, elementos, versiones de flujo y evaluaciones), PML (informes de estado, presupuestos previstos, partidas de coste, facturas, riesgos, tareas, WBS y dependencias), registro de riesgos GRC (riesgos, tareas y ocurrencias de mitigación y enlaces a fichas), hallazgos de cumplimiento GRC (y análisis asociados), decisiones de arquitectura (con enlaces a diagramas libres), Statements of Architecture Work (con sus imágenes), diagramas libres, portales web y encuestas.
- **Reglas de automatización** — las [reglas](automations.md) de **Admin > Automatizaciones**, con las fichas, personas, roles y etiquetas que nombran apuntando a sus copias en el destino. Cada regla llega **en pausa**, sea cual sea su estado en el origen. Una regla que ya existe en el destino se deja como está. Una regla que nombra algo que el destino no tiene, o que llama a un host que el destino no permite, aparece en la lista de cosas por corregir y no se puede activar hasta corregirlo. La dirección completa de un webhook viaja en el archivo: trate el paquete en consecuencia.
- **Informes y vistas del inventario públicos o compartidos** — el paquete contiene su contenido y la referencia al propietario. Las nuevas copias son privadas. Las copias existentes conservan los ajustes de acceso del destino.
- **Activos** — los archivos adjuntos binarios, las imágenes del texto de decisiones y SoAW, el XML de diagramas y BPMN, y el logo/favicon viajan como archivos separados dentro de la carpeta `assets/` del paquete.

La sección **Diagramas** también incluye el dibujo guardado de **Relaciones entre objetos de negocio**. La importación conserva las posiciones de los nodos cuando las fichas y las relaciones reciben nuevos identificadores en el destino. Los borradores se quedan en el navegador donde se editaron. Las eliminaciones pendientes del inventario se quedan en la sesión de edición original.

La hoja **StakeholderRoles** incluye el ajuste **Obligatorio** en `is_required`. Un paquete antiguo sin la columna conserva el ajuste del rol coincidente en destino. Un rol nuevo importado así es opcional. La importación puede dejar roles obligatorios vacíos, que aparecen en el detalle de calidad.

## Qué nunca se incluye

Los tipos de ficha incluyen sus requisitos de aprobación. Las asignaciones de Draw.io 4.0 incluyen excepciones de subtipo, dirección de relación y modo Access. Los viewpoints de Studio 3.2, Enterprise Objects y formas preferidas permanecen en el destino. Se conserva un subtipo local asignado que se omita. El historial de revisiones de Draw.io y los recibos de envío nativos permanecen locales.

Cada instancia conserva los siguientes datos, incluso al importar archivos antiguos.

- **Preferencias personales** — tarjetas y diagramas favoritos, informes privados y vistas privadas del inventario.
- **Acceso a informes y vistas** — la visibilidad, los destinatarios, los permisos de edición, la elección de vista predeterminada y la publicación OData permanecen en cada instancia. Las nuevas vistas tienen OData desactivado.
- **Acceso y conexiones** — SSO, roles de directorio, registro autónomo, MCP, proveedor de IA, correo y URL pública, conexiones y asignaciones de ServiceNow.
- **Estado de las automatizaciones** — la configuración de Automatizaciones, los hosts de webhook permitidos, los secretos de firma, el registro de actividad y las fichas que cada regla ya ha tratado.
- **Credenciales y estado operativo** — contraseñas, claves API, secretos de extensiones, indicadores de tareas programadas y avisos de actualizaciones y extensiones.


- **Los resultados de análisis de TurboLens** (análisis de proveedores, clústeres de duplicados, evaluaciones de modernización, evaluaciones de arquitectura guardadas) y el historial de KPI del panel son locales a la instancia — vuelva a ejecutar los análisis en el destino. Los hallazgos de cumplimiento son la excepción y sí se transfieren.
- **Estado local del navegador** — no se transfiere: el orden ocasional de columnas de la cuadrícula del inventario está en el navegador, no en la base de datos. El diseño guardado en una vista pública o compartida se transfiere con ella.

## Exportar

1. Abra **Administración → Configuración → Migración → Transferencia de workspace**.
2. (Opcional) marque **Incluir tarjetas archivadas** para añadir el inventario archivado al paquete.
3. Haga clic en **Exportar paquete**. Su navegador descarga `workspace_export_<timestamp>.zip`.

## Importar

1. En la instancia de **destino**, abra **Administración → Configuración → Migración → Transferencia de workspace**.
2. Bajo **Importar workspace**, haga clic en **Elegir paquete…** y seleccione el `.zip` que exportó.
3. Turbo EA analiza el paquete y muestra una **vista previa de simulación** — una tabla por sección de cuántas entidades se crearían, actualizarían, omitirían o están en conflicto. Aún no se escribe nada.
4. Revise la vista previa y, a continuación, haga clic en **Aplicar importación**.

Si el servidor se reinicia mientras se está realizando una importación, deje la página abierta mientras se vuelve a conectar y comprueba el estado de la transferencia. Si indica que se ha interrumpido, revise el espacio de trabajo de destino, haga clic en **Descartar** y vuelva a cargar el archivo para obtener una vista previa nueva.

La importación es **idempotente**: el metamodelo y la configuración se emparejan por clave, las tarjetas por id externo o por tipo + ruta de jerarquía, y los usuarios por correo electrónico. Volver a importar el mismo paquete es seguro — las entidades ya presentes se omiten en lugar de duplicarse. Los tipos de metamodelo built-in existentes conservan su identidad; solo se fusiona su esquema editable. Esto también vale para las tarjetas archivadas incluidas en el paquete: se reconocen en lugar de crearse de nuevo.

La primera importación de un dibujo guardado de **Relaciones entre objetos de negocio** puede incorporarlo a un destino en el que nunca se haya guardado un dibujo de este tipo. Si el destino ya tiene uno guardado, aunque esté vacío, la importación conserva el dibujo y sus posiciones. Consulte el desglose de **Referencias** para ver los objetos de negocio o los vínculos que la importación no pudo resolver. Si en el destino ya hay otra aplicación maestra para un objeto de negocio, el conflicto se indica en los resultados de **Relaciones** y el vínculo nuevo conserva su configuración CRUD.

### Cómo leer la vista previa

- **Filas omitidas.** Una fila puede omitirse porque los mismos datos ya existen o porque permanecen locales. Abra una sección para ver los motivos y los mensajes de conflicto o error.
- **Aviso de versión.** La vista previa muestra desde qué versión de Turbo EA se exportó el paquete y advierte cuando difiere de la instancia que importa. La advertencia es solo informativa — la importación se ejecuta igualmente — pero exportar e importar en la misma versión es la vía más segura.
- **Las referencias siguen a las tarjetas.** Las tarjetas, relaciones y etiquetas reciben nuevos identificadores internos en el destino. Todo lo que las referencia — las tarjetas y relaciones dibujadas en un diagrama, las tarjetas vinculadas y los procesos llamados de un flujo de proceso, el alcance y los filtros de un informe guardado, los destinatarios y respuestas de una encuesta, el filtro de etiquetas de un portal o de una vista guardada, el enlace de una tarea — se traduce a los identificadores del destino. Despliegue una sección para ver el desglose **Referencias**. Una entrada contada como *no incluida en el paquete* apunta a una tarjeta archivada o eliminada en el origen y se deja como estaba; marque **Incluir tarjetas archivadas** al exportar para llevar las tarjetas archivadas y todo lo vinculado a ellas.
- El paquete PML conserva el presupuesto planificado, las partidas, las facturas y sus vínculos, los campos configurados y la asignación del cronograma. La vista previa señala filas sin padre y asignaciones incompatibles. Las partidas antiguas sin presupuesto siguen siendo asignables. Las importaciones repetidas omiten filas idénticas e informan de las diferencias. Se conserva la precisión del importe y el formato de las referencias.
- **Paquetes de una versión anterior.** Un paquete exportado antes de Turbo EA 2.158.13 no incluye identificadores internos. Sus diagramas se vuelven a vincular por tipo de tarjeta y nombre, usando las tarjetas vinculadas a cada diagrama para distinguir dos tarjetas con el mismo nombre; una forma que sigue coincidiendo con varias tarjetas se deja sin cambios y se indica en los mensajes. Las demás referencias de un paquete así no se pueden traducir: si puede, vuelva a exportar desde un origen con 2.158.13 o posterior.
- **Reparar una importación anterior.** Si importó un paquete con una versión anterior y sus diagramas muestran ahora sus tarjetas como eliminadas, vuelva a importar el mismo paquete. Las filas que siguen exactamente como las dejó la primera importación se reparan y se cuentan como *Filas de una importación anterior reparadas*; lo que se haya editado desde entonces no se toca.

## Después de importar

- En una instancia nueva configure SSO, correo e IA y decida si habilita MCP y el registro autónomo.
- Las cuentas existentes conservan sus roles. Las nuevas usan el rol activo solicitado o, en su defecto, Viewer. Si no hay una alternativa activa, la cuenta afectada se omite y se informa. La importación conserva los estados de sistema y archivo de Viewer en el destino.
- Los usuarios que el destino aún no tiene se crean **desactivados**, porque las contraseñas nunca se transfieren. La vista previa y el resultado de la importación indican cuántos son; actívelos en **Administración → Usuarios** según sea necesario.
- **La propiedad sigue la dirección de correo del usuario.** Compruebe la cuenta correspondiente para las tareas asignadas y las nuevas copias privadas de informes y vistas públicos o compartidos. Cada usuario conserva sus favoritos, informes privados y vistas privadas existentes en el destino.


## Empezar de cero

No existe una función integrada de «deshacer importación». Para restablecer una instancia de destino y volver a importar desde cero, reiníciela una vez con `RESET_DB=true` (elimina y vuelve a crear todas las tablas y, a continuación, vuelve a sembrar los datos), y después vuelva a establecer `RESET_DB=false` **antes** del siguiente reinicio para no borrar los datos recién importados.

## Permisos

La Transferencia de workspace está protegida por dos permisos dedicados, ambos concedidos a los administradores:

- `admin.export_workspace` — exportar el paquete.
- `admin.import_workspace` — previsualizar y aplicar una importación.

Solo Admin puede importar cambios en el organigrama de **Organization**, sus asignaciones de partes interesadas o sus roles de puesto. Workspace Transfer conserva los indicadores de rol de puesto y el estado de las ramas huérfanas. Si el paquete no incluye el indicador de un rol, se importa desactivado. Una importación no puede volver a conectar una rama suspendida para restablecer la herencia de permisos ni cambiar la activación de los conos de visibilidad en el destino. Cuando los conos estén disponibles, Admin puede reanudar la herencia de una rama huérfana volviéndola a vincular explícitamente a un elemento superior activo y válido del organigrama.
