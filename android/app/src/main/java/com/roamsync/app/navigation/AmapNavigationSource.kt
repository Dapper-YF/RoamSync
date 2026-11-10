package com.roamsync.app.navigation

import android.content.Context
import android.view.View
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.lang.reflect.Proxy
import javax.inject.Inject
import javax.inject.Singleton

/** The only class that names AMap runtime types. Reflection keeps callback API drift contained. */
@Singleton class AmapNavigationSource @Inject constructor(@ApplicationContext private val context: Context) : NavigationSource {
    private val mutable = MutableStateFlow(NavigationRuntimeState())
    override val state: StateFlow<NavigationRuntimeState> = mutable.asStateFlow()
    private var navi: Any? = null
    private var naviView: View? = null
    private var listener: Any? = null
    private var callbackGeneration = 0L

    private fun init(generation: Long) {
        if (navi != null) return
        val key = com.roamsync.app.BuildConfig.AMAP_ANDROID_KEY
        check(key.isNotBlank()) { "未配置 Android 高德 Key" }
        try {
            val setting = Class.forName("com.amap.api.navi.NaviSetting")
            setting.getMethod("updatePrivacyShow", Context::class.java, Boolean::class.javaPrimitiveType, Boolean::class.javaPrimitiveType).invoke(null, context, true, true)
            setting.getMethod("updatePrivacyAgree", Context::class.java, Boolean::class.javaPrimitiveType).invoke(null, context, true)
            val clazz = Class.forName("com.amap.api.navi.AMapNavi")
            clazz.getMethod("setApiKey", Context::class.java, String::class.java).invoke(null, context, key)
            navi = clazz.getMethod("getInstance", Context::class.java).invoke(null, context)
            val listenerClass = Class.forName("com.amap.api.navi.AMapNaviListener")
            listener = Proxy.newProxyInstance(listenerClass.classLoader, arrayOf(listenerClass)) { proxy, method, args ->
                if (method.declaringClass == Any::class.java) return@newProxyInstance when (method.name) {
                    "hashCode" -> System.identityHashCode(proxy)
                    "equals" -> proxy === args?.firstOrNull()
                    "toString" -> "RoamSync navigation listener $generation"
                    else -> null
                }
                if (generation != callbackGeneration || mutable.value.lifecycle in setOf(NavigationLifecycle.STOPPING,NavigationLifecycle.STOPPED)) return@newProxyInstance null
                when (method.name) {
                    "onCalculateRouteSuccess", "onCalculateMultipleRoutesSuccess" -> mutable.value = mutable.value.copy(lifecycle =
                        if (mutable.value.lifecycle in setOf(NavigationLifecycle.NAVIGATING,NavigationLifecycle.REROUTING)) NavigationLifecycle.NAVIGATING else NavigationLifecycle.ROUTE_READY, error = null)
                    "onCalculateRouteFailure", "onError" -> mutable.value = mutable.value.copy(lifecycle = NavigationLifecycle.FAILED, error = "高德路线规划失败")
                    "onStartNavi" -> {
                        val expected = if (mutable.value.observationSource == "real_gps") 1 else 2
                        mutable.value = if ((args?.firstOrNull() as? Number)?.toInt() == expected)
                            mutable.value.copy(lifecycle = NavigationLifecycle.NAVIGATING)
                        else mutable.value.copy(lifecycle = NavigationLifecycle.FAILED,error = "导航模式与请求不一致，请重新开始")
                    }
                    "onArriveDestination", "onEndEmulatorNavi" -> mutable.value = mutable.value.copy(lifecycle = NavigationLifecycle.ARRIVED)
                    // AMap's local reroute is presentation/runtime state.  The
                    // backend route revision remains authoritative until the
                    // existing route-refresh request has been acknowledged.
                    "onReCalculateRouteForYaw", "onReCalculateRouteForTrafficJam" -> mutable.value = mutable.value.copy(lifecycle = NavigationLifecycle.REROUTING)
                    "onLocationChange" -> updateLocation(args?.firstOrNull())
                    "onNaviInfoUpdate" -> updateNaviInfo(args?.firstOrNull())
                }; null
            }
            clazz.getMethod("addAMapNaviListener", listenerClass).invoke(navi, listener)
        } catch (e: Exception) { throw IllegalStateException("导航引擎初始化失败：${e.message}", e) }
    }
    private fun updateLocation(location: Any?) {
        location ?: return
        val coordinate = runCatching { location.javaClass.getMethod("getCoord").invoke(location) }.getOrNull() ?: return
        val latitude = runCatching { coordinate.javaClass.getMethod("getLatitude").invoke(coordinate) as Number }.getOrNull()?.toDouble() ?: return
        val longitude = runCatching { coordinate.javaClass.getMethod("getLongitude").invoke(coordinate) as Number }.getOrNull()?.toDouble() ?: return
        val accuracy = runCatching { location.javaClass.getMethod("getAccuracy").invoke(location) as Number }.getOrNull()?.toFloat()
        val captured = runCatching { location.javaClass.getMethod("getTime").invoke(location) as Number }.getOrNull()?.toLong()
        mutable.value = mutable.value.copy(longitude = longitude, latitude = latitude, locationAccuracyMeters = accuracy, locationObservedAtMillis = captured)
    }
    override suspend fun calculate(input: NavigationRouteInput, generation: Long) {
        callbackGeneration = generation
        disposeEngine()
        mutable.value = NavigationRuntimeState(input.binding, NavigationLifecycle.CALCULATING, generation, routeRevision = input.binding.routeRevision)
        try {
            require(input.coordinateSystem.lowercase() == "gcj02") { "当前正式行程坐标不是 GCJ-02，不能直接交给高德导航" }
            require(input.travelMode in setOf("walk","driving")) { "实时导航当前支持步行和驾车，公交请使用路线查询。" }
            init(generation)
            val point = Class.forName("com.amap.api.navi.model.NaviLatLng")
            val start = point.getConstructor(Double::class.javaPrimitiveType, Double::class.javaPrimitiveType).newInstance(input.originLatitude, input.originLongitude)
            val end = point.getConstructor(Double::class.javaPrimitiveType, Double::class.javaPrimitiveType).newInstance(input.destinationLatitude, input.destinationLongitude)
            // v11 exposes both a NaviPoi overload and the legacy three-List
            // overload.  Reflection order is not an API contract, so fence the
            // selection by its erased first parameter type instead of taking
            // the first four-argument method.
            navi!!.javaClass.getMethod("setIsNaviTravelView",Boolean::class.javaPrimitiveType).invoke(navi,input.travelMode == "walk")
            val result = if (input.travelMode == "walk") {
                navi!!.javaClass.getMethod("calculateWalkRoute",point,point).invoke(navi,start,end) as? Boolean ?: false
            } else navi!!.javaClass.methods.firstOrNull {
                it.name == "calculateDriveRoute" &&
                    it.parameterTypes.size == 4 &&
                    it.parameterTypes[0] == java.util.List::class.java
            }
                ?.invoke(navi, listOf(start), listOf(end), emptyList<Any>(), 0) as? Boolean ?: false
            if (!result) mutable.value = mutable.value.copy(lifecycle = NavigationLifecycle.FAILED, error = "高德未接受路线规划请求")
        } catch (e: Exception) { mutable.value = mutable.value.copy(lifecycle = NavigationLifecycle.FAILED, error = "路线规划失败：${e.message}") }
    }
    override suspend fun startSimulation(generation: Long) {
        start(generation, false)
    }
    override suspend fun startGps(generation: Long) { start(generation, true) }
    private fun start(generation: Long, gps: Boolean) {
        check(generation == callbackGeneration && mutable.value.lifecycle == NavigationLifecycle.ROUTE_READY) { "请先等待当前路线核实完成" }
        mutable.value = mutable.value.copy(observationSource = if (gps) "real_gps" else "simulation", longitude = null,
            latitude = null, locationAccuracyMeters = null, locationObservedAtMillis = null)
        try {
            if (gps) check(androidx.core.content.ContextCompat.checkSelfPermission(context, android.Manifest.permission.ACCESS_FINE_LOCATION) == android.content.pm.PackageManager.PERMISSION_GRANTED) { "实时导航需要精确定位权限" }
            val accepted = navi!!.javaClass.getMethod("startNavi",Int::class.javaPrimitiveType).invoke(navi, if (gps) 1 else 2) as? Boolean == true
            check(accepted) { "高德未接受导航启动请求" }
        } catch (e: Exception) { mutable.value = mutable.value.copy(lifecycle = NavigationLifecycle.FAILED, error = "导航启动失败：${e.message}") }
    }
    override suspend fun stop(generation: Long) {
        callbackGeneration = generation; mutable.value = mutable.value.copy(lifecycle = NavigationLifecycle.STOPPING, generation = generation)
        disposeEngine()
        mutable.value = mutable.value.copy(lifecycle = NavigationLifecycle.STOPPED)
    }
    private fun updateNaviInfo(info: Any?) { if (info == null) return; fun value(vararg names: String) = names.firstNotNullOfOrNull { n -> runCatching { info.javaClass.getMethod(n).invoke(info) }.getOrNull() }
        val seconds = (value("getPathRetainTime", "getRouteRemainTime") as? Number)?.toInt(); val meters = (value("getPathRetainDistance", "getRouteRemainDis") as? Number)?.toInt()
        mutable.value = mutable.value.copy(remainingDistanceMeters = meters ?: mutable.value.remainingDistanceMeters, remainingDurationSeconds = seconds ?: mutable.value.remainingDurationSeconds, etaEpochMillis = seconds?.let { System.currentTimeMillis() + it * 1000L }, currentRoad = value("getCurRoadName") as? String, nextInstruction = value("getNextRoadName") as? String)
    }
    override fun createNavigationView(): View? = runCatching { if (naviView == null) { naviView = Class.forName("com.amap.api.navi.AMapNaviView").getConstructor(Context::class.java).newInstance(context) as View; naviView!!.javaClass.methods.firstOrNull { it.name == "onCreate" }?.invoke(naviView, null) }; naviView }.getOrNull()
    override fun releaseNavigationView() { naviView?.let { view -> runCatching { view.javaClass.methods.firstOrNull { it.name == "onDestroy" }?.invoke(view) } }; naviView = null }
    private fun disposeEngine() {
        val engine = navi ?: return
        runCatching { listener?.let { engine.javaClass.getMethod("removeAMapNaviListener",Class.forName("com.amap.api.navi.AMapNaviListener")).invoke(engine,it) } }
        listener = null
        runCatching { engine.javaClass.getMethod("stopNavi").invoke(engine) }
        releaseNavigationView()
        runCatching { engine.javaClass.getMethod("destroy").invoke(null) }
        navi = null
    }
}
