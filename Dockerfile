FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
RUN mkdir -p /data && chown 10001:10001 /data
COPY --chmod=0555 .blood/drip /usr/local/bin/drip
USER 10001:10001
WORKDIR /data
ENTRYPOINT ["drip"]
CMD ["serve"]
