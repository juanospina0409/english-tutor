# Informe de la fase 0: mediciones en tu equipo (2026-12-15)

Equipo: Ryzen AI 5 330 (4 núcleos / 8 hilos), WSL con 10 GB de memoria, sin tarjeta de video dedicada (todo corre en el procesador).
Los datos crudos están en `results/`.

## Veredicto
- **El modo local sirve para conversar.** El tutor empieza a hablar unos 4 a 6 s después de que terminas de hablar.
- **La tarjeta de análisis local es lenta** (unos 20 s) y comete algunos errores de contenido. Hay que optimizarla en la fase 1.
- **La pronunciación local sirve como guía, pero no tiene precisión profesional.** Detectó los 3 errores hechos a propósito. En conversación libre se le escapan los errores que convierten una palabra en otra palabra real (leave → live).

## 1. El tutor (Ollama)
| | gemma3:4b ✅ elegido | qwen3:4b ❌ |
|---|---|---|
| Empieza a responder | 1.6 s | 1.8 s |
| Respuesta completa | 5.6 s | 33 s (escribe su razonamiento como si fuera la respuesta) |
| Detecta si hay error | 10/10 | 9/10 |
| Tarjeta de análisis | 18 s en promedio (máximo 57 s) | 14 s |
| Formato válido de la tarjeta | 9/10 | 10/10 |

Fallos de gemma3:4b en las tarjetas:
- Inventó un error que no existía ("the → it").
- Un error se corrigió en la frase pero no aparece en la lista (buyed → bought), y otro al revés (explain me).
- Algunas explicaciones salieron en inglés.
- A veces la "frase más natural" es un comentario en vez de una frase.

## 2. Voz (con audio limpio)
| Pieza | Tiempo |
|---|---|
| Voz del tutor (Kokoro, voz af_heart) | Genera el audio 2.5 veces más rápido que lo que dura (~1.5 s por frase); también funciona a 0.75x |
| Voz a texto `base.en` / `small.en` | ~1.3 s / ~2.9 s por frase, transcripción exacta |
| Reconocimiento de sonidos (wav2vec2) | ~1.5 s por frase |

## 3. Pronunciación con tu voz (13 grabaciones)
El método por palabra (v1) no sirve: los cortes del audio quedan mal alineados y todo sale marcado. El método que sí funciona (v2):
1. Reconoce los sonidos de la frase completa.
2. Los alinea con la pronunciación de referencia (espeak-ng).
3. Ignora las palabras gramaticales cortas (a, the, to…).
4. Suma una segunda señal: cuando Whisper entiende otra palabra, por ejemplo "weather" → "weird".

| Error hecho a propósito | ¿Lo detectó? |
|---|---|
| 11. comfortable → *com-for-TEI-bol* | ✅ Por los sonidos |
| 12. thought → *tot* | ✅ Por los sonidos |
| 13. leave → *liv* | ✅ Solo comparando con el guion. ❌ En conversación libre "live" es una palabra real y no se nota |

Palabras marcadas en tu lectura normal:
- with, development, vegetables, village, glass, schedule, event, thought, three thousand, city, leave.
- weather y south las marcaron los sonidos y también Whisper ("weird", "suit").

Son errores típicos de hispanohablantes (th, la v/b, la "i" corta o larga, vocales reducidas), pero **no los verificó una persona**. No se sabe cuántos son falsas alarmas.

## Recomendaciones para la fase 1
- Tutor local: gemma3:4b. Tarjeta con formato estricto de respuesta, ejemplos en las instrucciones, explicaciones cortas y validación de que lo que dice sea coherente.
- Voz a texto: `base.en` para el texto en vivo y `small.en` para el texto final. Pasarle el audio ya cargado, porque abrir archivos falla por PyAV.
- Pronunciación: método v2 + señal de Whisper + que el tutor deduzca la palabra que quisiste decir según el contexto. Convertir los números a palabras ("3000" → three thousand).
- Si buscas precisión profesional: usar Azure Pronunciation Assessment como opción principal y este método como respaldo.
