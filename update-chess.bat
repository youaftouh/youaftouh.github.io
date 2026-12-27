@echo off
setlocal
cd /d "%~dp0"

echo Synchronizing with origin/gh-pages...
git pull --no-rebase origin gh-pages
if errorlevel 1 (
    echo Could not merge origin/gh-pages. Resolve the Git conflict, then run this again.
    exit /b 1
)

echo Fetching new Chess.com posts...
"%LOCALAPPDATA%\Programs\Python\Python313\python.exe" -X utf8 -B "%~dp0scripts\update_content.py" chess
if errorlevel 1 exit /b %errorlevel%

git diff --quiet -- _data/chess_blogs.yml
if not errorlevel 1 (
    echo No new chess posts found.
    exit /b 0
)

git add -- _data/chess_blogs.yml
git commit -m "Update Chess.com blog archive"
if errorlevel 1 exit /b %errorlevel%

git push origin HEAD:gh-pages
if not errorlevel 1 exit /b 0

echo Remote changed during the update. Merging and retrying the push...
git pull --no-rebase origin gh-pages
if errorlevel 1 (
    echo Could not merge the latest remote changes. Resolve the Git conflict, then run this again.
    exit /b 1
)
git push origin HEAD:gh-pages
exit /b %errorlevel%
