''''''
cd info_segugio

poetry install

eval $(poetry env activate)



chainlit run tests/__init__.py


''''''