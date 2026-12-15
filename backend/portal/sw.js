self.addEventListener('push',e=>e.waitUntil(self.registration.showNotification('复诊提醒',{
 body:'近期有复诊安排，点击查看时间。',tag:'pci-review',icon:'/pci.svg'
})))
self.addEventListener('notificationclick',e=>{
 e.notification.close()
 e.waitUntil(clients.openWindow('/portal/'))
})
