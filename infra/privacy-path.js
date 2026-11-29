// Associate with the default behavior's viewer-request event.
function handler(event) {
    var request = event.request;
    if (request.uri === '/privacy') {
        return {
            statusCode: 308,
            statusDescription: 'Permanent Redirect',
            headers: { location: { value: '/privacy/' } }
        };
    }
    if (request.uri === '/privacy/') {
        request.uri = '/privacy/index.html';
    }
    return request;
}
