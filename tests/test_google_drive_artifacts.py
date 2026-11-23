from life_mcp.google_drive_artifacts import GoogleDriveArtifactPort
import pytest


class Call:
    def __init__(self, result):
        self.result=result
    def execute(self):
        return self.result


class Files:
    def __init__(self):
        self.list_calls=0
    def get_media(self,**kw):
        assert kw['fileId']=='file-1'
        return Call(b'picture')
    def list(self,**kw):
        self.list_calls+=1
        assert "'folder-1' in parents" in kw['q']
        if self.list_calls==1:
            return Call({'files':[{'id':'file-1','name':'Infografico.png'}],'nextPageToken':'page2'})
        return Call({'files':[{'id':'file-2','name':'Flashcards.md'}]})


class Client:
    def __init__(self):
        self.f=Files()
    def files(self):
        return self.f


def test_get_binary_file():
    assert GoogleDriveArtifactPort(Client()).read_file('file-1')==b'picture'


def test_full_pagination_of_folder():
    response=GoogleDriveArtifactPort(Client()).list_folder('folder-1')
    assert [x['name'] for x in response]==['Infografico.png','Flashcards.md']


def test_no_inferred_parent():
    with pytest.raises(ValueError):
        GoogleDriveArtifactPort(Client()).list_folder('')
