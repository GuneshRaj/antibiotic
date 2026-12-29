# Reference proofs

Throwaway code that proved the PRD's design on Blood 0.0.26, Linux x86-64. Do not build the product on it.

Needs Blood 0.0.26, Clang 16+, Python 3, and `curl`.

## hosts/: one page, several hosts

```sh
cd hosts && blood pkg lock && blood check && blood test
blood build spike.main -o web             # simple server: a slow page blocks everyone
blood build spike.pooled.main -o pooled   # worker pool: it does not
blood build spike.prefork.main -o prefork # one of several processes; PORT=8101 ./prefork
blood build spike.lambda.main -o bootstrap
python3 mock_lambda.py ./bootstrap        # plays Lambda's Runtime API on port 9001
```

Servers use port 8080. Try `/orders?name=<b>x&item=a`, `/slow`, and `/boom`, which crashes the process on purpose.

Known shortcuts in `lambda.blood`: ignores request headers and cookies, treats bodies as text, and has no error reporting.

## transpile/: .abx to Blood, with SQL

```sh
cd transpile && mkdir -p gen && python3 mini.py site/orders.abx gen/orders.blood
blood pkg lock && blood check && blood test
blood build mini.main -o site.bin && ./site.bin   # http://127.0.0.1:8080/orders?min=50
```

- `probe/p.blood`: page errors with `?`, redirect with early return, `match`.
- `probe/w.blood`: worker pool, each request opening SQLite. Port 8300, `/p?q=1`.
- `probe/pg.blood`: worker pool sharing a PostgreSQL pool. Needs a local database `abx` with user `abx`, the throwaway password in the file, and a table `orders(id serial primary key, total bigint)`.
