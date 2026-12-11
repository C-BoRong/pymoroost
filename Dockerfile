FROM alpine:3.22
ARG APK_MIRROR=https://dl-cdn.alpinelinux.org/alpine/v3.22
RUN printf '%s/main\n%s/community\n' "$APK_MIRROR" "$APK_MIRROR" > /tmp/build-repos && apk --repositories-file /tmp/build-repos add --no-cache python3 ffmpeg font-wqy-zenhei && rm /tmp/build-repos
WORKDIR /opt/pymoroost
COPY app/ ./
COPY fnos/manifest /opt/fnos/manifest
ADD vendor/web-runtime.tar.gz ./web/runtime/
COPY . /tmp/pymoroost-source/
RUN tar czf web/source.tar.gz -C /tmp/pymoroost-source . && rm -r /tmp/pymoroost-source
ENV FONT=/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8765
CMD ["python3", "server.py"]
