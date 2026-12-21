FROM matrixdotorg/synapse:v1.140.0
RUN apt-get update && apt-get install -y --no-install-recommends gettext-base sudo wget
COPY start.sh /g07-start.sh
RUN sed -i -e 's/\r$//' -e '/^apt update$/d' -e '/^apt-get install /d' -e 's/--report-stats=yes/--report-stats=no/' /g07-start.sh
