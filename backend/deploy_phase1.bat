@echo off
REM ================================================================
REM PHASE 1 - SCRIPT DE DEPLOIEMENT RAPIDE
REM ================================================================

echo.
echo ================================================================
echo   POKER GHOST - DEPLOIEMENT PHASE 1
echo   Objectif: Scale 30 utilisateurs simultanes
echo ================================================================
echo.

REM 1. Verification configuration
echo [1/5] Verification configuration...
python -c "from database import engine; assert engine.pool.__class__.__name__ == 'NullPool', 'NullPool not configured'; print('  OK - NullPool configure')"
if errorlevel 1 goto :error

python -c "from models import StatsProcessingQueue; print('  OK - StatsProcessingQueue model ready')"
if errorlevel 1 goto :error

echo.

REM 2. Git status
echo [2/5] Git status...
git status --short
echo.

REM 3. Tests (optionnel)
set /p run_tests="Executer les tests locaux ? (o/n): "
if /i "%run_tests%"=="o" (
    echo.
    echo [3/5] Execution tests...
    python test_phase1_optimizations.py
    if errorlevel 1 (
        echo.
        echo ERREUR: Tests echoues
        pause
        exit /b 1
    )
) else (
    echo [3/5] Tests skipped
)

echo.

REM 4. Commit
echo [4/5] Git commit...
set /p do_commit="Commiter les changements ? (o/n): "
if /i "%do_commit%"=="o" (
    git add .
    git commit -m "Phase 1: PgBouncer NullPool + UPSERT atomique + Batch DELETE

- Fix: NullPool pour PgBouncer Transaction Mode (database.py)
- Feat: UPSERT atomique /import/list (main.py)
- Feat: Batch DELETE + Bulk INSERT /import/details-batch (main.py)
- Chore: Suppression index redondants (migrations/phase1_optimize_indexes.sql)
- Test: Scripts validation Phase 1
- Docs: Guides test et deploiement

Impact attendu:
- Throughput: 10 -> 30 users simultanes (3x)
- Latency /import/list: 500ms -> 200ms
- Latency /import/details-batch: 10s -> 4s
- Race conditions: 5%% -> 0%%
"
    echo   OK - Commit cree
) else (
    echo   Commit skip
)

echo.

REM 5. Push
echo [5/5] Deploiement Railway...
set /p do_push="Pusher vers Railway (production) ? (o/n): "
if /i "%do_push%"=="o" (
    git push origin main
    echo.
    echo ================================================================
    echo   DEPLOIEMENT EN COURS SUR RAILWAY
    echo   Verifiez: https://railway.app
    echo ================================================================
) else (
    echo   Push skip - Deploiement manuel requis
)

echo.
echo ================================================================
echo   PHASE 1 DEPLOYEE
echo.
echo   PROCHAINES ETAPES:
echo   1. Executer migration SQL dans Supabase SQL Editor:
echo      migrations/phase1_optimize_indexes.sql
echo.
echo   2. Monitorer Railway logs (24h):
echo      railway logs --tail 100
echo.
echo   3. Verifier metriques:
echo      - Latency /import/list ^< 300ms
echo      - Latency /import/details-batch ^< 5s
echo      - Error rate ^< 0.1%%
echo      - 0 erreur "prepared statement"
echo.
echo   4. Si OK -> Phase 2 (Async Stats)
echo ================================================================
echo.
pause
exit /b 0

:error
echo.
echo ERREUR: Verification echouee
echo Verifiez les modifications dans database.py et models.py
pause
exit /b 1
