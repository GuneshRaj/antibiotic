# Build first with: abx build
# Then from the project folder: docker build -f Dockerfile -t my-site .
FROM debian:bookworm-slim
WORKDIR /srv
COPY dist/ /srv/
USER nobody
ENV PORT=8080
EXPOSE 8080
# Needs `public = true` under [server] in abx.toml, or the container cannot be reached.
# Run with: docker run --restart=always -p 127.0.0.1:8080:8080 my-site
CMD ["/srv/site"]
