FROM postgres:16-alpine

USER root
RUN apk add --no-cache age aws-cli bash

COPY backup/backup.sh /usr/local/bin/backup.sh
COPY backup/entrypoint.sh /usr/local/bin/backup-entrypoint.sh
RUN chmod 755 /usr/local/bin/backup.sh /usr/local/bin/backup-entrypoint.sh

USER postgres
ENTRYPOINT ["/usr/local/bin/backup-entrypoint.sh"]
