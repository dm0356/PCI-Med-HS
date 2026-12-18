self.addEventListener('push',e=>e.waitUntil(self.registration.showNotification('复诊提醒',{
 body:e.data?.text() || '请打开患者端查看复诊计划。',tag:'pci-review',icon:'/pci.svg'
})))
self.addEventListener('notificationclick',e=>{
 e.notification.close()
 e.waitUntil(clients.openWindow('/portal/'))
})
