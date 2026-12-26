# Límites de solicitudes del backend

Turbo EA limita algunas solicitudes API por IP. Mantenga `RATELIMIT_ENABLED=true` hasta que una política externa proteja todos los accesos al backend. El ajuste afecta a todas las cuotas SlowAPI integradas, sin excepciones por IP ni modo por usuario.

## Dónde se cuentan las solicitudes

```text
Browser  -> edge Nginx -> backend API -> SlowAPI on selected routes
MCP user -> edge Nginx -> MCP server -> backend API -> same route checks
```

El servidor MCP suele llamar directamente al backend. Una pasarela API delante de Nginx puede omitir ese segundo tramo. Una malla de servicios también necesita una política explícita para asumir los controles.

Cada proceso del backend cuenta en memoria por clave de cliente y ruta real sin cadena de consulta. Un ID de recurso distinto en la ruta puede tener otro contador. Los métodos con igual ruta y límite pueden compartirlo. La primera solicitud contabilizada abre una ventana de un minuto. Reiniciar borra los contadores. Los procesos y réplicas tienen cuotas independientes.

### ¿Qué IP cuenta?

- Por defecto se usa el origen de la conexión directa. Con `TRUST_PROXY_HEADERS=true` y una dirección válida distinta en `X-Real-IP`, la clave combina ambas direcciones.
- Nginx incluido sobrescribe `X-Real-IP`. Si hay otro proxy delante, incluya en `NGINX_TRUSTED_PROXIES` solo direcciones o rangos CIDR de proxies fiables. Revise las direcciones en el [registro de auditoría](audit-log.md).
- Mantenga privado el backend. Con acceso directo, `TRUST_PROXY_HEADERS=false` impide al cliente elegir la dirección reenviada que se contabiliza.

Dos empleados tras la misma NAT pueden compartir diez solicitudes de acceso por minuto. Tras seis y cuatro solicitudes por el mismo proxy y proceso backend, la siguiente en esa ventana recibe HTTP 429. Los éxitos también cuentan. Las llamadas MCP directas pueden compartir así la IP del servidor MCP.

## Cuotas integradas

Las demás operaciones no heredan automáticamente una cuota predeterminada.

| Área | Solicitudes por minuto |
|---|---|
| Autenticación | 5 por operación para registro, olvido y restablecimiento de contraseña. 10 para iniciar sesión. 20 para el callback SSO. |
| Diagramas y portales públicos | 20 por callback SSO. Lecturas del portal, 240 para tarjetas, 60 para cartera o mapa de procesos y 120 para un flujo de proceso. |
| Sesiones MCP | 120 creaciones, 600 renovaciones y 60 revocaciones. Solo operaciones de sesión. |
| Automatizaciones | 60 para cambios de reglas, levantar suspensiones y usar plantillas. 30 para ejecuciones, pruebas, ajustes y cambios de secretos de webhook. |
| Idiomas personalizados | 30 para catálogo, 10 para instalación o traducción y 600 para el paquete. |
| Extensiones | 30 para el catálogo comunitario y 10 por ruta de instalación. |
| Encuestas | 60 para respuestas y cada vista previa de costes o licencias. |

Al agotarse la cuota el backend devuelve HTTP 429. Espere la siguiente ventana sin depender de la cabecera `Retry-After`. Compruebe si respondió el backend o un proxy externo antes de cambiar el límite.

## Ejemplos de configuración

### Docker Compose

En instalaciones autónomas conserve el valor predeterminado en el archivo `.env` del despliegue.

```dotenv
RATELIMIT_ENABLED=true
```

Verificada la cobertura externa, delegue con `RATELIMIT_ENABLED=false` y vuelva a crear el backend con el entorno actualizado. En una copia temporal de desarrollo ejecute `python dev/compose.py up` desde esa copia. Reiniciar el contenedor no aplica los cambios del entorno Compose.

### Helm

Para delegar en una pasarela o malla de servicios configurada use un booleano en el archivo de valores de [Kubernetes](kubernetes.md).

```yaml
backend:
  rateLimitEnabled: false
```

Elimine duplicados de `RATELIMIT_ENABLED` en `backend.extraEnv`. Aplique los valores en la siguiente actualización de Helm. La opción equivalente es `--set backend.rateLimitEnabled=false`.

## Verificación y reversión

1. En un entorno aislado compruebe las distintas direcciones de cliente e identifique quienes evitan el proxy perimetral.
2. Con los límites integrados activos, compruebe la política externa desde el navegador y entre servicios. Incluya acceso, recuperación de contraseña y sesiones MCP. Use cuentas de prueba y revise el origen de HTTP 429 en los registros.
3. Desactive las cuotas internas solo tras superar las comprobaciones. Confirme el control externo. Si alguna ruta queda sin protección, restaure `true` y vuelva a crear o desplegar el backend.

Siguen activos el bloqueo de cuentas por accesos fallidos y el límite independiente de lotes de escritura de extensiones (`EXTENSION_MAX_BATCHES_PER_MINUTE`). El contrato OpenAPI publicado incluye posibles respuestas HTTP 429 en ambas configuraciones.
