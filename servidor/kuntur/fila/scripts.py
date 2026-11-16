"""Scripts Lua de la fila (E09 §6). Cada operacion es **un** script: Redis lo ejecuta atomico, asi
que leer y escribir la cola no se intercala con otra operacion (riesgo de T-036 en G01).

Todos reciben las mismas claves y los mismos primeros argumentos:

- ``KEYS[1..6]``: ``estado``, ``seq``, ``previa``, ``espera``, ``turnos`` y ``activos`` del ambito
  (E02 §13). ``KEYS[7..]``: ``activos`` de los **demas** ambitos vivos, para el cupo global
  (E09 §6.1).
- ``ARGV[1]`` ``ahora_ms`` (del ``Reloj``, nunca ``TIME`` de Redis), ``ARGV[2]`` ``'1'`` si el
  ambito es ``general``, ``ARGV[3]`` ritmo por minuto, ``ARGV[4]`` ``fila_max_activos``,
  ``ARGV[5]`` duracion del pase en ms y ``ARGV[6]`` la cuenta (o ``en_pausa`` en ``tick``).

Los numeros vuelven como texto: Redis trunca a entero un numero de Lua devuelto, y ``fichas``
tiene fraccion.
"""

_PRELUDIO = """
local K_ESTADO, K_SEQ, K_PREVIA = KEYS[1], KEYS[2], KEYS[3]
local K_ESPERA, K_TURNOS, K_ACTIVOS = KEYS[4], KEYS[5], KEYS[6]
local ahora = tonumber(ARGV[1])
local es_general = ARGV[2] == '1'
local ritmo_arg = tonumber(ARGV[3])
local max_global = tonumber(ARGV[4])
local pase_ms = tonumber(ARGV[5])

-- Rafaga maxima de la cubeta: 10 s de ritmo (E09 §6.4).
local function rafaga(ritmo)
  return math.max(ritmo / 6, 1)
end

-- general esta siempre abierta (E09 §6.1) y toma ritmo y cupo de los parametros en cada
-- operacion. Se crea en su primer uso con la cubeta llena: no tiene apertura que sortear, asi que
-- quien llega sin congestion entra de inmediato (E07 §5 regla 6). Una preventa sin estado no
-- existe para la fila.
local function asegurar()
  if redis.call('EXISTS', K_ESTADO) == 1 then
    if es_general then
      redis.call('HSET', K_ESTADO, 'ritmo_por_min', tostring(ritmo_arg),
        'max_activos', tostring(max_global))
    end
    return true
  end
  if not es_general then
    return false
  end
  redis.call('HSET', K_ESTADO, 'estado', 'abierta',
    'admitidos_hasta', redis.call('GET', K_SEQ) or '0',
    'ritmo_por_min', tostring(ritmo_arg), 'max_activos', tostring(max_global),
    'fichas', tostring(rafaga(ritmo_arg)), 'ultimo_tick_ms', tostring(ahora),
    'abre_en_ms', '0')
  return true
end

-- E09 §6.3: la primera operacion con ahora >= abre_en abre la fila y sortea la sala previa.
local function abrir_si_corresponde()
  local est = redis.call('HMGET', K_ESTADO, 'estado', 'abre_en_ms')
  if est[1] ~= 'programada' or ahora < tonumber(est[2] or '0') then
    return
  end
  while true do
    local cuenta = redis.call('SPOP', K_PREVIA)  -- extrae al azar: RN-40
    if not cuenta then
      break
    end
    local o = redis.call('INCR', K_SEQ)
    redis.call('HSET', K_TURNOS, cuenta, o)
    redis.call('ZADD', K_ESPERA, o, cuenta)
  end
  redis.call('HSET', K_ESTADO, 'estado', 'abierta', 'fichas', '0',
    'ultimo_tick_ms', tostring(ahora))
end

-- Pases vigentes. Se cuentan por vencimiento y no con ZCARD: un pase vencido que el tick aun no
-- borro no ocupa cupo.
local function vivos(clave)
  return redis.call('ZCOUNT', clave, '(' .. tostring(ahora), '+inf')
end

-- E09 §6.1: min(su max_activos, fila_max_activos - activos de los demas ambitos).
local function cupo()
  local propio = max_global
  if not es_general then
    propio = tonumber(redis.call('HGET', K_ESTADO, 'max_activos') or '') or max_global
  end
  local otros = 0
  for i = 7, #KEYS do
    otros = otros + vivos(KEYS[i])
  end
  return math.min(propio, max_global - otros)
end

local function con_estado(r)
  r[#r + 1] = redis.call('HGETALL', K_ESTADO)
  return r
end
"""

# E09 §6.2. Respuesta: {tipo, ordinal, vence_ms, estado}.
UNIRSE = (
    _PRELUDIO
    + """
local cuenta = ARGV[6]
if not asegurar() then
  return {'NO_EXISTE'}
end
abrir_si_corresponde()
local estado = redis.call('HGET', K_ESTADO, 'estado')
if estado == 'agotada' then
  return con_estado({'AGOTADA', '', ''})
end
local ord = redis.call('HGET', K_TURNOS, cuenta)
if ord then
  local vence = redis.call('ZSCORE', K_ACTIVOS, cuenta)
  if vence and tonumber(vence) > ahora then
    return con_estado({'ADMITIDO', ord, vence})
  end
  if redis.call('ZSCORE', K_ESPERA, cuenta) then
    return con_estado({'EN_ESPERA', ord, ''})
  end
  -- Pase vencido o consumido: turno nuevo al final (RN-41).
end
if estado == 'programada' then
  redis.call('SADD', K_PREVIA, cuenta)
  return con_estado({'ANTES_DE_APERTURA', '', ''})
end
ord = redis.call('INCR', K_SEQ)
redis.call('HSET', K_TURNOS, cuenta, ord)
local fichas = tonumber(redis.call('HGET', K_ESTADO, 'fichas') or '0')
if redis.call('ZCARD', K_ESPERA) == 0 and cupo() - vivos(K_ACTIVOS) >= 1 and fichas >= 1 then
  -- Via rapida: nadie espera.
  local vence = ahora + pase_ms
  redis.call('ZADD', K_ACTIVOS, vence, cuenta)
  redis.call('HSET', K_ESTADO, 'fichas', tostring(fichas - 1), 'admitidos_hasta', ord)
  return con_estado({'ADMITIDO', tostring(ord), tostring(vence)})
end
redis.call('ZADD', K_ESPERA, ord, cuenta)
return con_estado({'EN_ESPERA', tostring(ord), ''})
"""
)

# GET …/turnos/mio: la misma respuesta que UNIRSE; 'NINGUNO' si la cuenta no tiene turno vivo.
MIO = (
    _PRELUDIO
    + """
local cuenta = ARGV[6]
if not asegurar() then
  return {'NO_EXISTE'}
end
abrir_si_corresponde()
local ord = redis.call('HGET', K_TURNOS, cuenta)
if not ord then
  if redis.call('SISMEMBER', K_PREVIA, cuenta) == 1 then
    return con_estado({'ANTES_DE_APERTURA', '', ''})
  end
  return con_estado({'NINGUNO', '', ''})
end
local vence = redis.call('ZSCORE', K_ACTIVOS, cuenta)
if vence and tonumber(vence) > ahora then
  return con_estado({'ADMITIDO', ord, vence})
end
if redis.call('ZSCORE', K_ESPERA, cuenta) then
  return con_estado({'EN_ESPERA', ord, ''})
end
return con_estado({'NINGUNO', '', ''})
"""
)

# DELETE …/turnos/mio: sale de la fila y deja el pase (devuelve el cupo).
SALIR = """
local cuenta = ARGV[1]
redis.call('HDEL', KEYS[5], cuenta)
redis.call('ZREM', KEYS[4], cuenta)
redis.call('SREM', KEYS[3], cuenta)
redis.call('ZREM', KEYS[6], cuenta)
return 1
"""

# GET …/estado: solo lee (y crea general si aun no existe).
ESTADO = (
    _PRELUDIO
    + """
if not asegurar() then
  return {'NO_EXISTE'}
end
return con_estado({'OK'})
"""
)

# E09 §6.4. Respuesta: {resultado, admitidos_en_este_ciclo}.
TICK = (
    _PRELUDIO
    + """
local en_pausa = ARGV[6] == '1'
if not asegurar() then
  return {'NO_EXISTE', '0'}
end
abrir_si_corresponde()
if redis.call('HGET', K_ESTADO, 'estado') ~= 'abierta' then
  return {'CERRADA', '0'}
end
-- El ritmo de cada ciclo (en general ya lo escribio asegurar): un cambio aplica en el siguiente.
redis.call('HSET', K_ESTADO, 'ritmo_por_min', tostring(ritmo_arg))
redis.call('ZREMRANGEBYSCORE', K_ACTIVOS, '-inf', tostring(ahora))
local h = redis.call('HMGET', K_ESTADO, 'fichas', 'ultimo_tick_ms')
local fichas = tonumber(h[1] or '0') or 0
local ultimo = tonumber(h[2] or '') or ahora
-- Con el reloj de prueba hacia atras, dt seria negativo: no se quitan fichas.
local dt = math.min(math.max(ahora - ultimo, 0), 5000)
fichas = math.min(fichas + ritmo_arg * dt / 60000, rafaga(ritmo_arg))
local n = math.min(math.floor(fichas), cupo() - redis.call('ZCARD', K_ACTIVOS),
  redis.call('ZCARD', K_ESPERA))
if en_pausa then
  n = 0
end
if n > 0 then
  local lote = redis.call('ZPOPMIN', K_ESPERA, n)
  local mayor = 0
  for i = 1, #lote, 2 do
    redis.call('ZADD', K_ACTIVOS, ahora + pase_ms, lote[i])
    mayor = math.max(mayor, tonumber(lote[i + 1]))
  end
  fichas = fichas - n
  redis.call('HSET', K_ESTADO, 'admitidos_hasta', tostring(mayor))
else
  n = 0
end
if redis.call('ZCARD', K_ESPERA) == 0 then
  redis.call('HSET', K_ESTADO, 'admitidos_hasta', redis.call('GET', K_SEQ) or '0')
end
redis.call('HSET', K_ESTADO, 'fichas', tostring(fichas), 'ultimo_tick_ms', tostring(ahora))
return {'ABIERTA', tostring(n)}
"""
)

# GET /api/prueba/fila/{ambito} (V03 §2): cantidades, sin cuentas.
INTERNO = """
local ahora = ARGV[1]
return {
  redis.call('HGETALL', KEYS[1]),
  tostring(redis.call('ZCARD', KEYS[4])),
  tostring(redis.call('ZCOUNT', KEYS[6], '(' .. ahora, '+inf')),
  tostring(redis.call('SCARD', KEYS[3])),
  redis.call('GET', KEYS[2]) or '0',
}
"""
