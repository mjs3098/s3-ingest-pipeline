# Start from a specific Alpine version (pinned, not "latest", so builds are repeatable)
FROM alpine:3.24

# Folder inside the image where our app lives; later commands run from here
WORKDIR /app

# Copy our script from the repo into the image
COPY hello.sh .

# Make it executable (RUN executes at build time, and its result is saved in the image)
RUN chmod +x hello.sh

# Run the script once at build time and save its output as the page the web server serves
RUN ./hello.sh > index.html

# Install the httpd web server (not in the base image), then serve /app on port 8080 in the foreground
RUN apk add --no-cache busybox-extras
CMD ["httpd", "-f", "-p", "8080", "-h", "/app"]
