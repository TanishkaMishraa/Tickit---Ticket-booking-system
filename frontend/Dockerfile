FROM nginx:alpine

# Copy the static site straight into nginx's default serving directory.
COPY . /usr/share/nginx/html

# nginx's default config listens on 80, but Railway assigns its own port
# via $PORT — this small startup script rewrites the listen directive to
# match whatever port Railway gives us, then starts nginx normally.
RUN echo '#!/bin/sh' > /start.sh && \
    echo 'sed -i "s/listen\s*80;/listen ${PORT:-8080};/" /etc/nginx/conf.d/default.conf' >> /start.sh && \
    echo 'exec nginx -g "daemon off;"' >> /start.sh && \
    chmod +x /start.sh

EXPOSE 8080

CMD ["/start.sh"]