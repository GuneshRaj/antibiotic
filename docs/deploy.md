# Putting a site online

## On a server

```sh
abx build                      # dist/<name> and dist/public/
```

On Linux, Blood needs glibc 2.27 or newer. Build on the same kind of machine you deploy to, or use a container. Copy `dist/` to the server, then:

1. Put `ABX_SECRET` (if sessions are on) and `DATABASE_URL` in the service's environment. Make a secret with `openssl rand -hex 32`.
2. Run it with `deploy/abx-site.service`. **It must restart by itself**: one crashing page stops the program. In testing it was back within 0.1 seconds.
3. Put nginx or Caddy in front, from `deploy/`. The proxy handles HTTPS. In nginx, keep `proxy_next_upstream off`.

The server listens on this machine only, unless `[server] public = true`. `PORT` overrides the port. `/_abx/health` answers `ok`. Logs are one JSON line per request on standard error.

## On AWS Lambda

```sh
abx build --target lambda --arch arm64     # dist/lambda.zip and dist/template.yaml
```

The program must be built for Linux with a static C library:

- **On Linux, same processor:** `apt install musl-dev`.
- **On a Mac, or for the other processor:** `brew install zig`, then

  ```sh
  sh tools/musl-sysroot.sh arm64 ~/.abx/musl-arm64
  export BLOOD_MUSL_SYSROOT=~/.abx/musl-arm64
  ```

  This was tested on Linux building for arm64. **It has not been tried on a Mac yet.**

To put the example online with the AWS CLI, run `sh tools/deploy-lambda.sh`; add `remove` to take everything down again. It has been tested against a simulated AWS.

For your own site, create a function with runtime `provided.al2023`, handler `bootstrap`, the same architecture and a function URL, or run `sam deploy --guided --template-file dist/template.yaml`. Function URLs and API Gateway HTTP APIs work; REST APIs and load balancers do not. Answers are limited to 4 MB.

SQLite on Lambda is only useful for read-only data, because each copy of the function has its own disk.

## Before real users

- Blood is pre-alpha, and its authors say not to use it in production.
- Its TLS is unaudited. The proxy, or AWS, covers visitors. A `DATABASE_URL` that points to another machine, including Supabase, still goes through it.
- Do not use this for client, banking or personal data yet.
