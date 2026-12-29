"""The examples of the guide on https://jsonplaceholder.typicode.com: button, method, path, body, then what the server has to answer."""
GUIDE = [
    ("Get", "GET", "/posts/1", "", 200, '"id": 1,'),
    ("List", "GET", "/posts", "", 200, '"id": 100,'),
    ("Create", "POST", "/posts", '{"title":"foo","body":"bar","userId":1}', 201, '"id": 101'),
    ("Update", "PUT", "/posts/1", '{"id":1,"title":"foo","body":"bar","userId":1}', 200, '"body": "bar"'),
    ("Patch", "PATCH", "/posts/1", '{"title":"foo"}', 200, '"title": "foo"'),
    ("Delete", "DELETE", "/posts/1", "", 200, "{}"),
    ("Filter", "GET", "/posts?userId=1", "", 200, '"id": 10,'),
    ("Nested", "GET", "/posts/1/comments", "", 200, '"postId": 1,')]
