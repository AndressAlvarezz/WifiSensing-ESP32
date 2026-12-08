# Experimento: tamaño de ventana (datos reales, 18 sesiones, 2 clases)

Acierto dejando una sesión fuera (LOSO, 18 pliegues). Reacción ≈ ventana + suavizado del visor (0,75 s).

| Ventana | Nº ventanas | Baseline (LOSO) | Random Forest (LOSO) | RF ms/ventana | Reacción aprox. |
|---|---|---|---|---|---|
| 0.5 s | 2142 | 78.6 % | 86.9 % | 20.8 ms | 1.25 s |
| 1.0 s | 1062 | 80.5 % | 86.8 % | 18.6 ms | 1.75 s |
| 2.0 s | 522 | 81.4 % | 87.7 % | 21.9 ms | 2.75 s |
| 3.0 s | 342 | 81.9 % | 88.3 % | 20.9 ms | 3.75 s |
