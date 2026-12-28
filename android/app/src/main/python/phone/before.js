/* runs before the page's own script */
try{sessionStorage.setItem("tk",TK_PHONE.token);sessionStorage.setItem("ta",TK_PHONE.actor)}catch(e){}
/* the Toolkit is on this phone, so the page is always "online", also in flight mode */
Object.defineProperty(Navigator.prototype,"onLine",{configurable:true,get:()=>true});
window.addEventListener("offline",e=>e.stopImmediatePropagation(),true);
/* the app is already installed: no offline helper is needed */
try{delete Navigator.prototype.serviceWorker}catch(e){}
/* without a network a first GPS fix can take minutes; the page waits 20 seconds */
if(navigator.geolocation){const g=navigator.geolocation.getCurrentPosition.bind(navigator.geolocation);
  Geolocation.prototype.getCurrentPosition=function(ok,no,o){return g(ok,no,Object.assign({},o,{timeout:180000}))}}
