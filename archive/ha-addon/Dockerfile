ARG BUILD_FROM
FROM ${BUILD_FROM}

RUN apk add --no-cache python3

COPY run.sh /run.sh
COPY server.py /server.py
COPY index.html /index.html
COPY inventory.default.json /inventory.default.json
RUN chmod a+x /run.sh

CMD [ "/run.sh" ]
