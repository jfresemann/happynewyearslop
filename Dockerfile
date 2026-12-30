FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html *.mp3 *.webp /usr/share/nginx/html/
COPY fonts /usr/share/nginx/html/fonts
