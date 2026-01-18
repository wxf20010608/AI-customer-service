import request from './index'

export function rebuildIndex() {
  return request.post('/knowledge/index')
}

export function searchKnowledge(params) {
  return request.get('/knowledge/search', { params })
}

export function uploadDocument(file) {
  const formData = new FormData()
  formData.append('file', file)
  return request.post('/upload/file', formData, {
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}


