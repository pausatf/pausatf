







        window.onload = function() {



               initializeMenu("xcMenu", "xcActuator");



               initializeMenu("tfMenu", "tfActuator");



               initializeMenu("infoMenu", "infoActuator");







			   initializeMenu("linksMenu", "linksActuator");



        }



 <!--



function MM_reloadPage(init) {  //reloads the window if Nav4 resized







  if (init==true) with (navigator) {if ((appName=="Netscape")&&(parseInt(appVersion)==4)) {



    document.MM_pgW=innerWidth; document.MM_pgH=innerHeight; onresize=MM_reloadPage; }}







  else if (innerWidth!=document.MM_pgW || innerHeight!=document.MM_pgH) history.go(0);







}MM_reloadPage(true);//-->






Spry.Utils.addLoadListener(function() {
const legacyAnalytics = document.createElement("script");
legacyAnalytics.src = "/data/pausatf-legacy-analytics.js";
legacyAnalytics.setAttribute("data-provider", "google");
document.head.appendChild(legacyAnalytics);

});
