# Evaluación de TrafficSense

La pregunta experimental es cuánto aportan los datos de Tarapoto y la confirmación temporal a
la detección de eventos sin casco. El Hito 1 fija como referencias un mAP@0.5 de 0.80 en casco,
un error de aforo de hasta 10 % y 15 FPS en GPU de gama media. Las tres metas quedan pendientes de
la prueba real correspondiente.

| Variante | Evidencia obtenida | Pendiente |
| --- | --- | --- |
| YOLO11n COCO + ByteTrack | 250 fotogramas, 7.28 FPS a 1280 × 720 en CPU Intel Core i7-1355U, 0 cruces y modo SIN_MODELO_CASCO en el video de muestra sintético. | Error de aforo frente a conteo manual en una vía real. |
| Casco con datos públicos + confirmación temporal | Flujo de entrenamiento y evaluación preparado. | Entrenar, medir AP por clase y medir precisión, recall y F1 sobre la prueba local. |
| Casco con datos públicos y locales + confirmación temporal | Misma prueba y mismos parámetros de evaluación previstos. | Medir cuánto cambia el desempeño al incorporar datos locales. |
| Mismo peso mixto, decisión por un fotograma | Variante disponible en el evaluador. | Medir el cambio en falsos positivos y omisiones al retirar la ventana temporal. |

Se encontró el peso COCO local. No se encontraron pesos entrenados de casco, etiquetas YOLO ni
sesiones locales anotadas y autorizadas. La evidencia técnica incluye casos controlados de cabeza
no visible, dos ocupantes con estados distintos y alertas repetidas. En el primero, la moto queda
indeterminada. En el segundo, se genera una alerta deduplicada por motocicleta. Estos casos
comprueban la regla y no miden la calidad de la predicción sobre personas reales. La privacidad de
las evidencias exportables se debe verificar sobre grabaciones autorizadas antes de compartirlas.

La unidad del sistema es una moto rastreada durante una sesión. Para marcarla con casco, todos
los ocupantes asociados y detectados deben mostrar casco dentro de la regla temporal. Un
ocupante sin casco basta para disparar la alerta. Oclusiones y cambios de ID pueden afectar
tanto la cobertura como el aforo. El recorte para una segunda inferencia y la selección de clips
difíciles quedan sujetos a contar con datos para medir el flujo de cuadro completo.

## Guion de demostración de cinco minutos

1. **0:00–1:00.** Abre Streamlit y presenta el problema de aforo y casco. Selecciona un video
   real autorizado, muestra la línea virtual y verifica con conteo manual un cruce.
2. **1:00–2:00.** Con el peso especializado cargado, muestra una moto con decisión confirmada.
   Si aparece una alerta, abre su evidencia y revisa su estado.
3. **2:00–3:00.** Muestra una cabeza oculta y el estado indeterminado. Explica cómo cambia la
   cobertura y cómo se calcula el cumplimiento entre motos evaluadas.
4. **3:00–4:00.** Explica el tiempo transcurrido del archivo o la hora de captura y muestra el
   gráfico. Presenta la prueba local separada por sesión y las variantes de la tabla.
5. **4:00–5:00.** Presenta las métricas reales disponibles y un acierto y un error de la prueba.
   Mientras falten pesos y videos autorizados, muestra el resultado técnico de COCO y los casos
   controlados de las pruebas. Indica que el video sintético produjo cero cruces y deja como
   pendiente la demostración del cruce y del casco en video real.
