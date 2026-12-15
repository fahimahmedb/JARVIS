created_count=0
transport_calls=[]
after_read=None
class GhReadOnlyGet:
    def __init__(self, repo, gh, home, token, **kwargs):
        global created_count
        created_count += 1
        self.repo,self.kwargs=repo,kwargs
    def __call__(self, endpoint):
        transport_calls.append(endpoint)
        return {"fixture": True}
class GitHubDocumentReader:
    def __init__(self, repo, project, transport, **kwargs):
        self.repo,self.project,self.transport=repo,project,transport
    def read_document(self, grant, path):
        self.transport("repos/"+self.repo+"/git/ref/heads/main")
        if after_read is not None: after_read()
        return {"project":grant.project,"commit":grant.commit,"path":path,"blob":dict(grant.sources)[path],"fixture":True}
