#!/bin/sh
# Próba na osobnym, tymczasowym wolumenie. Oba obrazy muszą być dostępne lokalnie.
set -eu
old=${1:?Previous image required}
new=${2:?Candidate image required}
volume=$(docker volume create)
name=uco-rehearsal-$$
export DJANGO_SECRET_KEY=$(openssl rand -hex 32)
cleanup() {
    if [ "$?" -ne 0 ]; then docker logs --tail 20 "$name" || true; fi
    docker rm -f "$name" >/dev/null 2>&1 || true
    docker volume rm "$volume" >/dev/null
}
trap cleanup EXIT
app() {
    docker run --rm -v "$volume:/data" -e DJANGO_SECRET_KEY "$@"
}
db() {
    app --entrypoint python "$new" -c "$1"
}
app "$old" python manage.py seed_demo
db 'import sqlite3
c = sqlite3.connect("/data/db.sqlite3")
c.backup(sqlite3.connect("/data/before.sqlite3"))
assert c.execute("select count(*) from timetable_classsession").fetchone()==(12,)'
if app "$new" python -c 'import sqlite3,sys
c=sqlite3.connect("/data/db.sqlite3")
c.execute("select * from timetable_loginwindow")
c.execute("drop table timetable_classsession")
sys.exit(42)'; then
    exit 1
else
    test "$?" -eq 42
fi
db 'import sqlite3
c=sqlite3.connect("/data/before.sqlite3")
assert c.execute("pragma integrity_check").fetchall()==[("ok",)]
c.backup(sqlite3.connect("/data/db.sqlite3"))'
app "$old" python manage.py migrate --check
db 'import sqlite3
c=sqlite3.connect("/data/db.sqlite3")
assert c.execute("select count(*) from timetable_classsession").fetchone()==(12,)'
db 'import sqlite3
c=sqlite3.connect("/data/db.sqlite3")
c.execute("update auth_user set is_active=0 where username=?",("admin",))
c.commit()'
docker run -d --name "$name" -p 127.0.0.1::8000 -v "$volume:/data" -e DJANGO_SECRET_KEY \
    -e DJANGO_ENV=production -e DJANGO_ALLOWED_HOSTS=example.org -e DJANGO_TRUST_PROXY=1 \
    -e DJANGO_HSTS_SECONDS=300 "$new"
probe() {
    curl -fsS -H 'Host: example.org' -H 'X-Forwarded-Proto: https' "$base$1"
}
for phase in startup restart; do
    if [ "$phase" = restart ]; then docker restart "$name"; fi
    base=http://$(docker port "$name" 8000/tcp)
    for attempt in $(seq 1 30); do
        if probe /healthz/ 2>/dev/null | grep -q '"ok"'; then break; fi
        sleep 1
    done
    probe /healthz/ | grep -q '"ok"'
    probe / | grep -q 'Plan zajęć'
    probe /static/uco/plan.css | grep -q '.lesson'
    probe /static/uco/bootstrap.min.css >/dev/null
    probe /api/v1/classes/ | grep -q '"count":12'
    probe /api/v1/semesters/ | grep -q '"count":1'
done
printf '%s\n' 'Migration failure, recovery and restart verified.'
