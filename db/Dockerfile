# PostgreSQL with pgvector, on the same Alpine base as before.
#
# Don't replace this with the Debian-based pgvector/pgvector image: it sorts text
# differently, which silently corrupts the indexes of a database created on Alpine.
FROM postgres:17-alpine AS build
ARG PGVECTOR_VERSION=0.8.1
RUN apk add --no-cache build-base \
 && wget -qO- "https://github.com/pgvector/pgvector/archive/refs/tags/v${PGVECTOR_VERSION}.tar.gz" | tar xz \
 && make -C "pgvector-${PGVECTOR_VERSION}" OPTFLAGS="" with_llvm=no install

FROM postgres:17-alpine
COPY --from=build /usr/local/lib/postgresql/vector.so /usr/local/lib/postgresql/
COPY --from=build /usr/local/share/postgresql/extension/vector* /usr/local/share/postgresql/extension/
