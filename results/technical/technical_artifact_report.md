# Technický report artefaktov

## Rozsah
- Zahrnutí študenti: 159.
- Detegované projektové jednotky vo finálnych artefaktoch: 237.
- Pipeline analyzuje iba `artifacts/`; týždenné `genai/` snapshoty nie sú súčasťou tohto reportu.
- Build/test/lint/runtime kroky boli v tomto behu vyhodnocované lokálnym hybridným runnerom.
- Docker backend bol v tomto behu zapnutý; výsledky kontajnerového overenia sú v samostatných sekciách a CSV.

## Build, testy a lint
- Jednotky s build/check konfiguráciou: 176 z 237 (74.3%).
- Build/check reálne spustený: 151 jednotiek; úspešný: 95 (62.9% zo spustených).
- Jednotky s test konfiguráciou: 76; testy úspešné: 15 (19.7% z nakonfigurovaných).
- Jednotky s lint konfiguráciou: 54; lint úspešný: 6 (11.1% z nakonfigurovaných).
- Runtime smoke úspešný: 93 projektových jednotiek.

## Ekosystémy
- node: 142
- docker-compose: 37
- python: 23
- java-maven: 22
- dotnet: 11
- unknown: 2

## Najčastejšie technické problémy
- vulnerabilities_found: 231
- typescript_or_type_error: 109
- external_service_required: 49
- command_failed: 48
- test_failures: 48
- runtime_start_failed: 43
- dependency_install_failed: 33
- lint_errors: 32

## Docker a kontajnerové prostredia
- Jednotky s Dockerfile: 116 z 237.
- `docker build` podľa Dockerfile nebol v tomto behu spustený (116 jednotiek malo Dockerfile, ale `PSI_TECH_DOCKERFILE_BUILD=0`).
- Jednotky s Docker Compose súborom: 58 z 237.
- Úspešná Docker Compose config kontrola: 57 (98.3% z jednotiek s Compose súborom).
- Kontajnerový build matrix spustený pre 151 jednotiek; aspoň jedno prostredie prešlo pri 95 jednotkách.
- Najčastejšie kontajnerové zlyhania: vulnerabilities_found:231; typescript_or_type_error:109; external_service_required:49; command_failed:48; test_failures:48; runtime_start_failed:43.

## Detail vykonaných krokov
- install: 341 krokov; stavy: success:295; failed:44; timeout:2; zlyhania: dependency_install_failed:33; typescript_or_type_error:7; dependency_resolution:4; timeout:2.
- build: 385 krokov; stavy: success:182; failed:157; not_run:46; zlyhania: typescript_or_type_error:50; command_failed:48; install_or_previous_step_failed:46; external_service_required:35.
- lint: 108 krokov; stavy: failed:74; not_run:23; success:11; zlyhania: typescript_or_type_error:42; lint_errors:32; install_or_previous_step_failed:23.
- test: 192 krokov; stavy: failed:91; not_run:76; success:25; zlyhania: install_or_previous_step_failed:76; test_failures:48; no_tests_found:20; typescript_or_type_error:10.
- runtime: 284 krokov; stavy: success:181; failed:64; not_run:39; zlyhania: runtime_start_failed:43; install_or_previous_step_failed:39; missing_module:12; external_service_required:9.
- security_audit: 247 krokov; stavy: failed:231; success:16; zlyhania: vulnerabilities_found:231.

## Konkrétne úspešné kroky
- aejxc / aejxc-01-root (dotnet, test): `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aejxc/aejxc-01-root/dotnet8:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 mcr.microsoft.com/dotnet/sdk:8.0 sh -lc dotnet test --nologo --no-restore`.
- aejxc / aejxc-02-frontend (node, runtime): `docker run --rm --name psi-runtime-aejxc-02-frontend-node20-30da94eb -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aejxc/aejxc-02-frontend/node20:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 -e PORT=58205 -e HOST=0.0.0.0 node:20-bookworm sh -lc npm run start`.
- aejxc / aejxc-02-frontend (node, runtime): `docker run --rm --name psi-runtime-aejxc-02-frontend-node22-778dc8cd -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aejxc/aejxc-02-frontend/node22:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 -e PORT=58259 -e HOST=0.0.0.0 node:22-bookworm sh -lc npm run start`.
- ahujk / ahujk-02-backend (java-maven, build): `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/ahujk/ahujk-02-backend/jdk17:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 maven:3.9-eclipse-temurin-17 sh -lc mvn -B -DskipTests package`.
- ahujk / ahujk-02-backend (java-maven, build): `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/ahujk/ahujk-02-backend/jdk21:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 maven:3.9-eclipse-temurin-21 sh -lc mvn -B -DskipTests package`.
- ahujk / ahujk-03-frontend (node, lint): `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/ahujk/ahujk-03-frontend/node20:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 node:20-bookworm sh -lc npm run lint`.
- ahujk / ahujk-03-frontend (node, runtime): `docker run --rm --name psi-runtime-ahujk-03-frontend-node20-5f22a84e -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/ahujk/ahujk-03-frontend/node20:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 -e PORT=58431 -e HOST=0.0.0.0 node:20-bookworm sh -lc npm run dev`.
- ahujk / ahujk-03-frontend (node, lint): `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/ahujk/ahujk-03-frontend/node22:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 node:22-bookworm sh -lc npm run lint`.

## Konkrétne zlyhania
- aaagw / aaagw-01-root (python, install): failed / dependency_install_failed cez `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aaagw/aaagw-01-root/python311:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 python:3.11-bookworm sh -lc python -m pip install -r requirements.txt` v `anonymized_repos/aaagw/artifacts`. Ukážka výstupu: ERROR: Invalid requirement: 'Ciele a rozsah' (from line 1 of requirements.txt) [notice] A new release of pip is available: 24.0 -> 26.1.2 [notice] To update, run: pip install --upgrade pip
- aaagw / aaagw-01-root (python, install): failed / dependency_install_failed cez `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aaagw/aaagw-01-root/python312:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 python:3.12-bookworm sh -lc python -m pip install -r requirements.txt` v `anonymized_repos/aaagw/artifacts`. Ukážka výstupu: able: 25.0.1 -> 26.1.2 [notice] To update, run: pip install --upgrade pip ERROR: Invalid requirement: 'Ciele a rozsah': Expected end or semicolon (after name and no valid version specifier) Ciele a rozsah ^ (from line 1 of requirements.txt)
- aejxc / aejxc-01-root (dotnet, build): failed / command_failed cez `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aejxc/aejxc-01-root/dotnet8:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 mcr.microsoft.com/dotnet/sdk:8.0 sh -lc dotnet build --nologo --no-restore` v `anonymized_repos/aejxc/artifacts`. Ukážka výstupu: NuGet restore. Otherwise, NuGet restore might have only partially completed, which might have been due to maximum path length restrictions. [/workspace/backend/AISTuke.Api/AISTuke.Api.csproj] 0 Warning(s) 1 Error(s) Time Elapsed 00:00:00.37
- aejxc / aejxc-02-frontend (node, build): failed / typescript_or_type_error cez `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aejxc/aejxc-02-frontend/node20:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 node:20-bookworm sh -lc npm run build` v `anonymized_repos/aejxc/artifacts/frontend`. Ukážka výstupu: se update: `npm i baseline-browser-mapping@latest -D` Browserslist: browsers data (caniuse-lite) is 9 months old. Please run: npx update-browserslist-db@latest Why you should do it regularly: https://github.com/browserslist/update-db#readme
- aejxc / aejxc-02-frontend (node, test): failed / missing_module cez `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aejxc/aejxc-02-frontend/node20:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 node:20-bookworm sh -lc npm run test` v `anonymized_repos/aejxc/artifacts/frontend`. Ukážka výstupu:  at _run10000 (node_modules/@jest/core/build/cli/index.js:320:7) at runCLI (node_modules/@jest/core/build/cli/index.js:173:3) Test Suites: 1 failed, 1 total Tests:       0 total Snapshots:   0 total Time:        1.586 s Ran all test suites.
- aejxc / aejxc-02-frontend (node, security_audit): failed / vulnerabilities_found cez `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aejxc/aejxc-02-frontend/node20:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 node:20-bookworm sh -lc npm audit --json` v `anonymized_repos/aejxc/artifacts/frontend`. Ukážka výstupu: info:0; low:11; moderate:16; high:28; critical:1
- aejxc / aejxc-02-frontend (node, build): failed / typescript_or_type_error cez `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aejxc/aejxc-02-frontend/node22:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 node:22-bookworm sh -lc npm run build` v `anonymized_repos/aejxc/artifacts/frontend`. Ukážka výstupu: se update: `npm i baseline-browser-mapping@latest -D` Browserslist: browsers data (caniuse-lite) is 9 months old. Please run: npx update-browserslist-db@latest Why you should do it regularly: https://github.com/browserslist/update-db#readme
- aejxc / aejxc-02-frontend (node, test): failed / missing_module cez `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aejxc/aejxc-02-frontend/node22:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 node:22-bookworm sh -lc npm run test` v `anonymized_repos/aejxc/artifacts/frontend`. Ukážka výstupu:  at _run10000 (node_modules/@jest/core/build/cli/index.js:320:7) at runCLI (node_modules/@jest/core/build/cli/index.js:173:3) Test Suites: 1 failed, 1 total Tests:       0 total Snapshots:   0 total Time:        1.822 s Ran all test suites.
- aejxc / aejxc-02-frontend (node, security_audit): failed / vulnerabilities_found cez `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/aejxc/aejxc-02-frontend/node22:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 node:22-bookworm sh -lc npm audit --json` v `anonymized_repos/aejxc/artifacts/frontend`. Ukážka výstupu: info:0; low:11; moderate:16; high:28; critical:1
- ahujk / ahujk-02-backend (java-maven, build): failed / jdk_incompatible cez `docker run --rm -v /Users/matejbendik/Desktop/dp/analysis/analysis/.work/docker_runs/ahujk/ahujk-02-backend/jdk8:/workspace -w /workspace -e CI=1 -e NO_COLOR=1 maven:3.9-eclipse-temurin-8 sh -lc mvn -B -DskipTests package` v `anonymized_repos/ahujk/artifacts/backend`. Ukážka výstupu:  switch to enable full debug logging. [ERROR] [ERROR] For more information about the errors and possible solutions, please read the following articles: [ERROR] [Help 1] http://cwiki.apache.org/confluence/display/MAVEN/MojoExecutionException

## Bezpečnostné signály
- Celkový počet redaktovaných bezpečnostných nálezov: 917.
- Nálezy s vysokou závažnosťou: 888.
- Hodnoty potenciálnych tajomstiev sa do CSV ani reportu neexportujú; uvádza sa len redaktovaný dôkaz.

## Príklady bezpečnostných nálezov
- aaagw / hardcoded_secret_assignment (high): `anonymized_repos/aaagw/artifacts/ais/SUPABASE_AUTHENTICATION_REPORT.md:240` -> password=<redacted>',
- aaagw / hardcoded_secret_assignment (high): `anonymized_repos/aaagw/artifacts/ais/SUPABASE_AUTHENTICATION_REPORT.md:260` -> password=<redacted>',
- aaagw / hardcoded_secret_assignment (high): `anonymized_repos/aaagw/artifacts/ais/lib/supabase/auth.ts:18` -> password=<redacted>,
- aaagw / hardcoded_secret_assignment (high): `anonymized_repos/aaagw/artifacts/ais/lib/supabase/auth.ts:52` -> password=<redacted>,
- aaagw / hardcoded_secret_assignment (high): `anonymized_repos/aaagw/artifacts/ais/test-supabase.js:48` -> password=<redacted>'
- aejxc / hardcoded_secret_assignment (high): `anonymized_repos/aejxc/artifacts/README.md:58` -> Password=<redacted>
- aejxc / hardcoded_secret_assignment (high): `anonymized_repos/aejxc/artifacts/README.md:64` -> Password=<redacted>
- aejxc / hardcoded_secret_assignment (high): `anonymized_repos/aejxc/artifacts/frontend/src/pages/admin/AdminUserPage.tsx:84` -> password=<redacted>,

## Výstupné CSV
- `technical_project_units.csv`: detegované projektové jednotky, ekosystém, build/test/lint konfigurácia a README/run signály.
- `technical_execution_results.csv`: každý spustený alebo preskočený krok vrátane príkazu, stavu, exit code, trvania a klasifikácie chyby.
- `technical_docker_environment_analysis.csv`: Dockerfile/Compose signály, Docker build/compose výsledky a agregát kontajnerového matrixu.
- `technical_build_matrix.csv`: výsledky kontajnerových build/execution krokov v image prostrediach, vrátane Java JDK 8/11/17/21 matrixu.
- `technical_code_quality.csv`: LOC, počty testovacích súborov, dlhé funkcie/triedy, zložitosť, duplicity a TODO/FIXME signály.
- `technical_code_size_distribution.csv`: histogramové intervaly dĺžok súborov, funkcií a tried pre metodické zdôvodnenie prahov.
- `technical_security_findings.csv`: redaktované bezpečnostné nálezy bez exportu tajných hodnôt.
- `technical_artifact_summary.csv`: agregovaný technický stav na úrovni študenta.
