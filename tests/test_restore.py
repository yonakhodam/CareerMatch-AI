import io,zipfile,pytest
from restore_runtime import inspect
from verify_runtime import metadata,local,check

@pytest.mark.parametrize('name',['../unsafe','/drive','C:bad','bad\\name','other'])
def test_unexpected(name):
    with zipfile.ZipFile(io.BytesIO(),'w') as z:
        z.writestr(name,b'x')
        with pytest.raises(RuntimeError):inspect(z,{'allowed':[1,'']})

def test_manifest():
    m,index=metadata()
    assert len(m['assets'])==40 and index['bytes']<400000000
    for k,v in m['source'].items():assert check(local(k),v)

def test_missing():
    with zipfile.ZipFile(io.BytesIO(),'w') as z:
        with pytest.raises(RuntimeError):inspect(z,{'a':[1,'']})
