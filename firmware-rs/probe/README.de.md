# Ressourcenmessung für den Rust-DSP

[English](README.md)

**Nur zur Analyse. Diese ELF-Datei niemals flashen.** Einstiegspunkt und Panic-Handler laufen in Endlosschleifen. Der Test bindet alle neun Funktionen der C-Schnittstelle des experimentellen Rust-DSP ein. ESPHome, Betriebssystem, Netzwerk, UART-Treiber und Boardstart fehlen. Der Test greift auf keine Hardware zu.

## Aus dem Stammverzeichnis des Repositorys ausführen

Benötigt werden Python ab 3.10, eine aktuelle stabile Rust-Version über rustup und die LLVM-Werkzeuge im PATH. Das Skript verwendet die festgeschriebenen Abhängigkeiten des Workspace, prüft die Symbole mit `llvm-nm` und zeigt mit `llvm-size` Abschnittsgrößen und ELF-Pfad an.

```sh
rustup target add riscv32imac-unknown-none-elf
python firmware-rs/probe/probe.py
```

Für statische Stackframe-Größen zusätzlich `llvm-readobj` und Rust Nightly in einer separaten Shell verwenden.

```sh
rustup toolchain install nightly --profile minimal --target riscv32imac-unknown-none-elf
RUSTUP_TOOLCHAIN=nightly python firmware-rs/probe/probe.py --stack-sizes
```

In PowerShell vor dem Python-Aufruf `$env:RUSTUP_TOOLCHAIN = "nightly"` setzen. Mit `llvm-objdump -d` auf der ausgegebenen ELF-Datei lassen sich die konstanten Rückgabewerte der Funktionen `*_size` und `*_align` prüfen. Beide Builds schreiben in denselben Pfad. Vor einem Wechsel Versionen und Ergebnisse festhalten.

## Messung mit den neuen Positions- und Kanalprüfungen

Der Quellstand für 0.1.2 ergab 34.226 Byte Code plus 768 Byte schreibgeschützte Daten (zusammen 34.994). Der Prozessorzustand wuchs auf 7.048 Byte bei Ausrichtung 8. Die FFI-Initialisierung belegte einen Stackframe von 192 Byte. Die drei verschachtelten Frames der Auswertung ergaben 192 + 4.256 + 1.664 = 6.112 Byte. Dies sind isolierte RV32IMAC-Bauwerte unter den folgenden Bedingungen. Größe und Ausrichtung immer aus der tatsächlich eingebundenen Bibliothek abfragen.

## Frühere Messung mit DSP 0.1.1

Das fertige Zielpaket war lokal nicht verfügbar. Für die Messung kamen Rust 1.100.1 mit separat aus den passenden Rust-Quellen gebautem `core` und `compiler_builtins`, Stack-Metadaten, `libm` 0.2.16, RV32IMAC, Größenoptimierung `s`, Fat LTO, eine Codegen-Einheit und Abbruch bei Panic zum Einsatz. Compiler und Linker-Einstellungen können die Zahlen verändern.

| Messgröße | Byte |
|---|---:|
| Code + schreibgeschützte Daten | 33.610 + 768 = 34.378 |
| Separat bereitgestellter Prozessorzustand, Ausrichtung 8 Byte | 7.032 |
| Konfiguration / Ausgabe | 80 / 60 |
| Eigener Stackframe der FFI-Initialisierung | 128 |
| Verschachtelte Frames von FFI evaluate, evaluate_phase_dsp und scan_uniform_goertzel | 208 + 4.240 + 1.664 = 6.112 |

Weitere Aufrufe, Interrupts und die umgebende Task kommen hinzu. **6.112 Byte reichen als Stackbudget nicht aus.** Vor einem Einsatz müssen maximale Stacknutzung, Laufzeit, Speicherreserve und vollständiges Firmware-Image am Zielgerät geprüft werden. Der Test belegt weder die Eignung für einen OTA-Slot noch Laufzeitverhalten, einen Größenvorteil gegenüber C++ oder Messgenauigkeit am Menschen.
