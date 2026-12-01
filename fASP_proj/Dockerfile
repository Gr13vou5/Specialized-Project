# fASP-proj on top of the fasp image (build/docker/fasp): same clingo and fASP, plus the dd BDD package.
#   docker build -t fasp-proj fASP_proj
#   docker run --rm -v "$PWD":/benchmark fasp-proj benchmarks/fASP/dataset/BBM/model_219.bnet
FROM fasp

RUN pip3.11 install dd

COPY fasp_proj.py /usr/local/bin/fasp_proj.py

ENTRYPOINT ["time", "-v", "python3.11", "/usr/local/bin/fasp_proj.py"]
