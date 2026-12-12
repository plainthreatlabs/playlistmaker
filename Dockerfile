FROM python:3.13.18-alpine
LABEL org.opencontainers.image.title="PlaylistMaker" \
      org.opencontainers.image.description="A web form for Navidrome smart playlists" \
      org.opencontainers.image.source="https://github.com/plainthreatlabs/playlistmaker" \
      org.opencontainers.image.licenses="MIT"
# tzdata: Alpine has no time zone files, and the log's times follow TZ
RUN apk add --no-cache tzdata
# Both belong to PlaylistMaker's user, so a named volume mounted at either is writable without a chown. /data
# is also open to any user (sticky, like /tmp): the install guides set `user:` to the playlists folder's owner,
# and a new data volume copies this folder's owner and mode. settings.json in it is mode 600.
RUN mkdir /playlists /data && chown 911:911 /playlists /data && chmod 1777 /data
COPY pagekit.py updates.py playlist_maker.py demo.py /app/
WORKDIR /app
USER 911:911
EXPOSE 9718
HEALTHCHECK --interval=60s --timeout=10s --retries=3 --start-period=30s \
  CMD ["python3", "-c", "import urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:9718/health',timeout=3).status<400 else 1)"]
CMD ["python", "-u", "/app/playlist_maker.py"]
