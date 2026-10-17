# Tool-assisted validation - priebežný report

- Spracované jednotky: 237.
- Trvanie aktuálneho procesu: 0.0 s.
- Build stavy: {'failed': 78, 'success': 120, 'not_run': 39}.
- Runtime/HTTP stavy: {'not_run': 117, 'failed': 42, 'http_reachable': 19, 'process_alive_http_unreachable': 18, 'launch_process_missing': 41}.
- ZAP stavy: {'not_run': 218, 'completed': 19}.
- Normalizované zlyhania: {'application_build_failed': 66, 'http_unreachable': 1420, 'command_failed': 3, 'buildpack_detection_failed': 9}.
- Agregované ZAP alerty: 115.

Výsledky tejto fázy sú oddelené od pôvodnej Docker matrix. ZAP sa spúšťa iba po úspešnom vytvorení obrazu, štarte kontajnera a úspešnej HTTP sonde.
