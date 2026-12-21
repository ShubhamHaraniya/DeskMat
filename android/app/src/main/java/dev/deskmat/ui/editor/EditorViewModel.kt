package dev.deskmat.ui.editor

import android.app.Application
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.SystemClock
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import dev.deskmat.DeskMatApp
import dev.deskmat.data.model.DeckConfig
import dev.deskmat.data.model.DeckSettings
import dev.deskmat.data.model.Page
import dev.deskmat.data.model.Profile
import dev.deskmat.data.model.Tile
import dev.deskmat.data.net.SaveResult
import dev.deskmat.domain.DeckNav
import dev.deskmat.domain.LayoutOps
import dev.deskmat.domain.VitalsPreset
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream

data class EditorState(
    val draft: DeckConfig,
    /** The profile the deck opens with (config.activeProfile on the PC). */
    val homeProfile: String = "",
    /** The PC revision the edit started from; used to detect edits made elsewhere meanwhile. */
    val baseRevision: Int,
    val pageIndex: Int = 0,
    val selected: String? = null,
    /** Open the full editor of the selected button at once ("Edit Button" from the home screen). */
    val inspect: Boolean = false,
    val canUndo: Boolean = false,
    val canRedo: Boolean = false,
    val dirty: Boolean = false,
    val saving: Boolean = false,
    val uploading: Boolean = false,
    val conflict: String? = null,
    val hasClipboard: Boolean = false,
)

/**
 * The layout editor. Works on a draft copy of the config; nothing reaches the PC until Save.
 * State is Compose snapshot state (not a Flow) so text fields bound to it never lag a frame.
 */
class EditorViewModel(app: Application) : AndroidViewModel(app) {
    val pluginActions get() = c.connection.pluginActions
    private val c = (app as DeskMatApp).container

    var state by mutableStateOf<EditorState?>(null)
        private set

    private val undoStack = ArrayDeque<DeckConfig>()
    private val redoStack = ArrayDeque<DeckConfig>()
    private var clipboard: Tile? = null
    private var lastKey: String? = null
    private var lastTime = 0L

    private val _messages = Channel<String>(Channel.BUFFERED)
    val messages: Flow<String> = _messages.receiveAsFlow()

    fun say(msg: String) {
        _messages.trySend(msg)
    }

    // ---- lifecycle --------------------------------------------------------------------------
    /**
     * Starts editing [profileId] (the profile the deck shows). Inside the editor the draft's
     * activeProfile means "the profile being edited"; the real default is kept in
     * [EditorState.homeProfile] and put back when saving.
     */
    fun begin(config: DeckConfig, profileId: String?, pageIndex: Int) {
        undoStack.clear()
        redoStack.clear()
        lastKey = null
        val edited = config.profiles.firstOrNull { it.id == profileId } ?: config.activeProfileOrFirst()
        val pages = edited?.pages?.size ?: 0
        if (edited == null || pages == 0) {
            say("The deck has no pages yet")
            return
        }
        state = EditorState(
            draft = config.copy(activeProfile = edited.id),
            homeProfile = config.activeProfileOrFirst()?.id ?: edited.id,
            baseRevision = config.revision,
            pageIndex = pageIndex.coerceIn(0, pages - 1),
            hasClipboard = clipboard != null,
        )
    }

    fun exit() {
        state = null
    }

    // ---- core edit/undo machinery -------------------------------------------------------------
    /**
     * Applies [transform] to the draft. Rapid edits with the same [key] (typing, dragging a
     * slider) are merged into one undo step. Returns false (and shows [failMsg]) if refused.
     */
    private fun edit(key: String?, failMsg: String? = null, transform: (DeckConfig) -> DeckConfig?): Boolean {
        val s = state ?: return false
        val next = transform(s.draft)
        if (next == null) {
            failMsg?.let(::say)
            return false
        }
        if (next == s.draft) return true
        val now = SystemClock.uptimeMillis()
        val merge = key != null && key == lastKey && now - lastTime < 1500
        if (!merge) {
            undoStack.addLast(s.draft)
            if (undoStack.size > 100) undoStack.removeFirst()
        }
        redoStack.clear()
        lastKey = key
        lastTime = now
        state = s.copy(draft = next, dirty = true, canUndo = undoStack.isNotEmpty(), canRedo = false)
        return true
    }

    private fun profileIndex(cfg: DeckConfig): Int =
        cfg.profiles.indexOfFirst { it.id == cfg.activeProfile }.takeIf { it >= 0 } ?: 0

    private fun withPages(cfg: DeckConfig, f: (List<Page>) -> List<Page>?): DeckConfig? {
        val pi = profileIndex(cfg)
        val profile = cfg.profiles.getOrNull(pi) ?: return null
        val pages = f(profile.pages) ?: return null
        val profiles = cfg.profiles.toMutableList().also { it[pi] = profile.copy(pages = pages) }
        return cfg.copy(profiles = profiles)
    }

    private fun editPage(key: String?, failMsg: String? = null, f: (Page) -> Page?): Boolean {
        val index = state?.pageIndex ?: return false
        return edit(key, failMsg) { cfg ->
            withPages(cfg) { pages ->
                val page = pages.getOrNull(index) ?: return@withPages null
                val updated = f(page) ?: return@withPages null
                pages.toMutableList().also { it[index] = updated }
            }
        }
    }

    fun currentPage(): Page? {
        val s = state ?: return null
        return s.draft.activeProfileOrFirst()?.pages?.getOrNull(s.pageIndex)
    }

    fun undo() {
        val s = state ?: return
        val prev = undoStack.removeLastOrNull() ?: return
        redoStack.addLast(s.draft)
        lastKey = null
        state = restore(s, prev)
    }

    fun redo() {
        val s = state ?: return
        val next = redoStack.removeLastOrNull() ?: return
        undoStack.addLast(s.draft)
        lastKey = null
        state = restore(s, next)
    }

    private fun restore(s: EditorState, cfg: DeckConfig): EditorState {
        val pages = cfg.activeProfileOrFirst()?.pages.orEmpty()
        val pageIndex = s.pageIndex.coerceIn(0, (pages.size - 1).coerceAtLeast(0))
        val selected = s.selected?.takeIf { id -> pages.getOrNull(pageIndex)?.tiles?.any { it.id == id } == true }
        return s.copy(
            draft = cfg, pageIndex = pageIndex, selected = selected, dirty = true,
            canUndo = undoStack.isNotEmpty(), canRedo = redoStack.isNotEmpty(),
        )
    }

    // ---- selection & pages ----------------------------------------------------------------------
    fun select(tileId: String?, inspect: Boolean = false) {
        state = state?.copy(selected = tileId, inspect = inspect)
    }

    /** The editor screen has opened the full editor the [inspect] flag asked for. */
    fun inspected() {
        state = state?.copy(inspect = false)
    }

    fun setPage(index: Int) {
        val s = state ?: return
        val count = s.draft.activeProfileOrFirst()?.pages?.size ?: return
        if (index in 0 until count) state = s.copy(pageIndex = index, selected = null)
    }

    fun addPage() {
        val s = state ?: return
        val current = currentPage() ?: return
        val id = LayoutOps.newId("p", LayoutOps.allPageIds(s.draft))
        val count = s.draft.activeProfileOrFirst()?.pages?.size ?: 0
        val page = Page(id = id, name = "Page ${count + 1}", rows = current.rows, cols = current.cols)
        val insertAt = s.pageIndex + 1
        if (edit(null) { cfg -> withPages(cfg) { it.toMutableList().apply { add(insertAt, page) } } }) {
            state = state?.copy(pageIndex = insertAt, selected = null)
        }
    }

    /** Adds the ready-made Vitals page after the current one, using the metrics the PC reports. */
    fun addVitalsPage(available: Set<String>) {
        val s = state ?: return
        val id = LayoutOps.newId("p", LayoutOps.allPageIds(s.draft))
        val page = VitalsPreset.page(id, available, LayoutOps.allTileIds(s.draft))
        val insertAt = s.pageIndex + 1
        if (edit(null) { cfg -> withPages(cfg) { it.toMutableList().apply { add(insertAt, page) } } }) {
            state = state?.copy(pageIndex = insertAt, selected = null)
            if (available.isEmpty()) say("Not connected: some vitals tiles may need changing once the PC is back")
        }
    }

    fun deletePage() {
        val s = state ?: return
        val count = s.draft.activeProfileOrFirst()?.pages?.size ?: 0
        if (count <= 1) {
            say("A profile needs at least one page")
            return
        }
        val index = s.pageIndex
        if (edit(null) { cfg -> withPages(cfg) { it.toMutableList().apply { removeAt(index) } } }) {
            state = state?.copy(pageIndex = (index - 1).coerceAtLeast(0), selected = null)
        }
    }

    fun movePage(delta: Int) {
        val s = state ?: return
        val from = s.pageIndex
        val to = from + delta
        val count = s.draft.activeProfileOrFirst()?.pages?.size ?: 0
        if (to !in 0 until count) return
        if (edit(null) { cfg ->
                withPages(cfg) { pages -> pages.toMutableList().apply { add(to, removeAt(from)) } }
            }
        ) {
            state = state?.copy(pageIndex = to)
        }
    }

    fun renamePage(name: String) {
        editPage("page-name:${state?.pageIndex}") { it.copy(name = name.take(40)) }
    }

    fun setGrid(rows: Int, cols: Int) {
        editPage(null, "Some tiles would not fit. Move or shrink them first.") { LayoutOps.setGrid(it, rows, cols) }
    }

    /** Pinch: -1 = zoom in (fewer, bigger cells), +1 = zoom out (more cells). */
    fun pinch(delta: Int) {
        val page = currentPage() ?: return
        val rows = (page.rows + delta).coerceIn(1, LayoutOps.MAX_GRID)
        val cols = (page.cols + delta).coerceIn(1, LayoutOps.MAX_GRID)
        if (rows != page.rows || cols != page.cols) setGrid(rows, cols)
    }

    // ---- tiles ------------------------------------------------------------------------------------
    fun addTileAt(row: Int, col: Int) {
        val s = state ?: return
        val id = LayoutOps.newId("t", LayoutOps.allTileIds(s.draft))
        val tile = Tile(id = id, row = row, col = col, label = "New", icon = "mi:add")
        if (editPage(null, "That cell is taken") { LayoutOps.add(it, tile) }) select(id)
    }

    /** Adds a ready-made button or widget at the first free spot on this page and opens it for editing. */
    fun addPreset(p: TilePreset) {
        val s = state ?: return
        val page = currentPage() ?: return
        val rs = p.rowSpan.coerceAtMost(page.rows)
        val cs = p.colSpan.coerceAtMost(page.cols)
        val spot = LayoutOps.findFree(page, rs, cs) ?: LayoutOps.findFree(page)
            ?: run { say("This page is full. Add a page, or remove something first."); return }
        val fits = LayoutOps.findFree(page, rs, cs) != null
        val id = LayoutOps.newId("t", LayoutOps.allTileIds(s.draft))
        val tile = Tile(
            id = id, row = spot.first, col = spot.second,
            rowSpan = if (fits) rs else 1, colSpan = if (fits) cs else 1,
            label = p.label, icon = p.icon, bg = p.bg, action = p.action, widget = p.widget,
            onLabel = p.onLabel, onIcon = p.onIcon, live = p.live,
        )
        if (editPage(null, "No room on this page") { LayoutOps.add(it, tile) }) select(id)
    }

    fun updateTile(id: String, key: String? = null, f: (Tile) -> Tile) {
        editPage(key?.let { "$it:$id" }) { page ->
            page.copy(tiles = page.tiles.map { if (it.id == id) f(it).copy(id = it.id) else it })
        }
    }

    fun move(id: String, row: Int, col: Int) {
        val t = currentPage()?.tiles?.firstOrNull { it.id == id } ?: return
        place(id, row, col, t.rowSpan, t.colSpan)
    }

    /** New size; the tile keeps its corner unless that would push it off the grid. */
    fun resize(id: String, rowSpan: Int, colSpan: Int) {
        val page = currentPage() ?: return
        val t = page.tiles.firstOrNull { it.id == id } ?: return
        val rs = rowSpan.coerceIn(1, page.rows)
        val cs = colSpan.coerceIn(1, page.cols)
        place(id, t.row.coerceAtMost(page.rows - rs), t.col.coerceAtMost(page.cols - cs), rs, cs)
    }

    /**
     * Moves and/or resizes a tile. The tiles it lands on make room; whatever no longer fits
     * goes to the next page (a new one is added when needed).
     */
    fun place(id: String, row: Int, col: Int, rowSpan: Int, colSpan: Int) {
        val index = state?.pageIndex ?: return
        var spilled = 0
        val ok = edit(null, "That doesn't fit on this page") { cfg ->
            withPages(cfg) { pages ->
                val page = pages.getOrNull(index) ?: return@withPages null
                val res = LayoutOps.place(page, id, row, col, rowSpan, colSpan) ?: return@withPages null
                val out = pages.toMutableList()
                out[index] = res.page
                spilled = res.spilled.size
                spill(out, index, res.spilled, cfg, page)
                out
            }
        }
        if (ok && spilled > 0) say(if (spilled == 1) "1 button moved to the next page" else "$spilled buttons moved to the next page")
    }

    /** Puts [tiles] on the pages after [index] (skipping folders), adding pages where needed. */
    private fun spill(out: MutableList<Page>, index: Int, tiles: List<Tile>, cfg: DeckConfig, like: Page) {
        for (t in tiles) {
            var to = index + 1
            while (true) {
                if (to >= out.size || out[to].folder) {
                    val pid = LayoutOps.newId("p", LayoutOps.allPageIds(cfg) + out.map { it.id })
                    out.add(to, Page(id = pid, name = "Page ${to + 1}", rows = like.rows, cols = like.cols))
                }
                val target = out[to]
                val rs = t.rowSpan.coerceAtMost(target.rows)
                val cs = t.colSpan.coerceAtMost(target.cols)
                val spot = LayoutOps.findFree(target, rs, cs)
                if (spot != null) {
                    out[to] = target.copy(tiles = target.tiles + t.copy(row = spot.first, col = spot.second, rowSpan = rs, colSpan = cs))
                    break
                }
                to++
            }
        }
    }

    /**
     * A drag or resize made while the phone is upright, on the automatic upright layout (4 columns).
     * The new order is kept, and the sideways page is laid out again in that order.
     */
    fun placeUpright(id: String, row: Int, col: Int, rowSpan: Int, colSpan: Int) {
        val index = state?.pageIndex ?: return
        val page = currentPage() ?: return
        val view = DeckNav.autoPortrait(page)
        val rs = rowSpan.coerceIn(1, 4)
        val cs = colSpan.coerceIn(1, view.cols)
        val tall = view.copy(rows = view.rows + rs + 1)
        val res = LayoutOps.place(tall, id, row, col, rs, cs) ?: run { say("That doesn't fit"); return }
        val byId = page.tiles.associateBy { it.id }
        val order = (LayoutOps.readingOrder(res.page.tiles) + res.spilled).mapNotNull { v ->
            byId[v.id]?.let { t -> if (t.id == id) t.copy(rowSpan = rs.coerceAtMost(page.rows), colSpan = cs) else t }
        }
        var moved = 0
        val ok = edit(null, "That doesn't fit on this page") { cfg ->
            withPages(cfg) { pages ->
                val out = pages.toMutableList()
                val (placed, left) = LayoutOps.flowPack(order, page.rows, page.cols)
                out[index] = page.copy(tiles = placed)
                moved = left.size
                spill(out, index, left, cfg, page)
                out
            }
        }
        if (ok && moved > 0) say(if (moved == 1) "1 button moved to the next page" else "$moved buttons moved to the next page")
    }

    /** A new button at the first free spot of this page. */
    fun addTileAnywhere() {
        val page = currentPage() ?: return
        val spot = LayoutOps.findFree(page) ?: run { say("This page is full. Add a page first."); return }
        addTileAt(spot.first, spot.second)
    }

    /** Moves a button from this page into the dock (made when there is none yet). */
    fun toDock(id: String) {
        val index = state?.pageIndex ?: return
        val t = currentPage()?.tiles?.firstOrNull { it.id == id } ?: return
        if (t.widget != null) { say("Widgets stay on the page. The dock is for buttons."); return }
        val ok = edit(null, "The dock holds 6. Take one out first.") { cfg ->
            withPages(cfg) { pages ->
                val out = pages.toMutableList()
                var d = out.indexOfFirst { it.dock }
                if (d < 0) {
                    val pid = LayoutOps.newId("p", LayoutOps.allPageIds(cfg))
                    out.add(Page(id = pid, name = "Dock", rows = 1, cols = 6, folder = true, dock = true))
                    d = out.size - 1
                }
                if (out[d].tiles.size >= 6) return@withPages null
                val page = out[index]
                out[index] = page.copy(tiles = page.tiles.filterNot { it.id == id },
                    portrait = page.portrait?.let { p -> p.copy(place = p.place - id) })
                val dock = out[d]
                out[d] = dock.copy(cols = 6, tiles = (dock.tiles.sortedBy { it.col } + t.copy(row = 0, rowSpan = 1, colSpan = 1))
                    .mapIndexed { i, x -> x.copy(col = i) })
                out
            }
        }
        if (ok) { select(null); say("Put in the dock") }
    }

    fun delete(id: String) {
        if (editPage(null) { LayoutOps.remove(it, id) }) select(null)
    }

    fun duplicate(id: String) {
        val s = state ?: return
        val page = currentPage() ?: return
        val src = page.tiles.firstOrNull { it.id == id } ?: return
        placeCopy(src, LayoutOps.allTileIds(s.draft))
    }

    fun copy(id: String) {
        clipboard = currentPage()?.tiles?.firstOrNull { it.id == id }
        state = state?.copy(hasClipboard = clipboard != null)
        say("Tile copied. Use Paste on any page.")
    }

    fun paste() {
        val s = state ?: return
        val src = clipboard ?: return
        placeCopy(src, LayoutOps.allTileIds(s.draft))
    }

    private fun placeCopy(src: Tile, taken: Set<String>) {
        val page = currentPage() ?: return
        val spot = LayoutOps.findFree(page, src.rowSpan, src.colSpan)
        val (rs, cs, pos) = when {
            spot != null -> Triple(src.rowSpan, src.colSpan, spot)
            else -> Triple(1, 1, LayoutOps.findFree(page) ?: run { say("This page is full"); return })
        }
        val id = LayoutOps.newId("t", taken)
        val copy = src.copy(id = id, row = pos.first, col = pos.second, rowSpan = rs, colSpan = cs,
            pcHotkey = null) // a shortcut can belong to one tile only
        if (editPage(null) { LayoutOps.add(it, copy) }) select(id)
    }

    fun updateDeck(key: String?, f: (DeckSettings) -> DeckSettings) {
        edit(key?.let { "deck:$it" }) { it.copy(deck = f(it.deck)) }
    }

    // ---- images ------------------------------------------------------------------------------------
    /** Uploads a picture as the tile's icon, or as its "on" icon for toggles. */
    fun uploadImage(uri: Uri, tileId: String, onIcon: Boolean = false) {
        val s = state ?: return
        if (s.uploading) return
        state = s.copy(uploading = true)
        viewModelScope.launch {
            try {
                val png = withContext(Dispatchers.IO) { loadScaledPng(uri) }
                val icon = c.connection.uploadIcon(png)
                updateTile(tileId) { if (onIcon) it.copy(onIcon = icon) else it.copy(icon = icon) }
            } catch (e: Exception) {
                say("Image upload failed: ${e.message}")
            } finally {
                state = state?.copy(uploading = false)
            }
        }
    }

    private fun loadScaledPng(uri: Uri): ByteArray {
        val resolver = getApplication<Application>().contentResolver
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) error("not an image")
        var sample = 1
        while (maxOf(bounds.outWidth, bounds.outHeight) / (sample * 2) >= 512) sample *= 2
        val bmp = resolver.openInputStream(uri)?.use {
            BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = sample })
        } ?: error("could not read the image")
        val scale = 256f / maxOf(bmp.width, bmp.height)
        val out = if (scale < 1f) {
            Bitmap.createScaledBitmap(bmp, (bmp.width * scale).toInt().coerceAtLeast(1),
                (bmp.height * scale).toInt().coerceAtLeast(1), true)
        } else bmp
        return ByteArrayOutputStream().use { stream ->
            out.compress(Bitmap.CompressFormat.PNG, 100, stream)
            stream.toByteArray()
        }
    }

    // ---- saving -------------------------------------------------------------------------------------
    fun save(force: Boolean = false) {
        val s = state ?: return
        if (s.saving) return
        if (!s.dirty) {
            exit()
            return
        }
        state = s.copy(saving = true, conflict = null)
        viewModelScope.launch {
            val home = s.homeProfile.takeIf { h -> s.draft.profiles.any { it.id == h } }
                ?: s.draft.profiles.first().id
            // Spots in a page's upright layout for tiles deleted here are dropped.
            val draft = s.draft.copy(
                activeProfile = home,
                profiles = s.draft.profiles.map { p -> p.copy(pages = p.pages.map(DeckNav::prunePortrait)) },
            )
            when (val r = c.connection.putConfig(draft, s.baseRevision, force)) {
                // These show on the deck, which is on screen once the editor closes.
                is SaveResult.Saved -> {
                    c.connection.showNotice("Saved to the PC")
                    exit()
                }
                is SaveResult.Pending -> {
                    // The PC shows the change for approval and sends a notice when it is decided.
                    c.connection.showNotice(r.message)
                    exit()
                }
                is SaveResult.Conflict -> state = state?.copy(saving = false, conflict = r.message)
                is SaveResult.Invalid -> {
                    state = state?.copy(saving = false)
                    say("The PC refused the layout: ${r.message}")
                }
                SaveResult.Offline -> {
                    state = state?.copy(saving = false)
                    say("Not connected to the PC. Your changes are kept; try Save again.")
                }
            }
        }
    }

    fun dismissConflict() {
        state = state?.copy(conflict = null)
    }

    /** Drops this edit and starts over from the PC's current config. */
    fun reloadFromPc() {
        val pc = c.connection.config.value ?: return exit()
        val page = state?.pageIndex ?: 0
        begin(pc, state?.draft?.activeProfile, page)
    }

    // ---- profiles ----------------------------------------------------------------------------------
    /** Shows another profile in the editor (not an edit: nothing to undo). */
    fun switchProfile(id: String) {
        val s = state ?: return
        if (s.draft.profiles.none { it.id == id } || id == s.draft.activeProfile) return
        state = s.copy(draft = s.draft.copy(activeProfile = id), pageIndex = 0, selected = null)
    }

    fun addProfile(name: String) {
        val s = state ?: return
        val taken = s.draft.profiles.map { it.id }.toSet()
        val pid = LayoutOps.newId("prof", taken)
        val pageId = LayoutOps.newId("p", LayoutOps.allPageIds(s.draft))
        val grid = currentPage()
        val profile = Profile(
            id = pid, name = name.trim().take(40).ifEmpty { "Profile ${s.draft.profiles.size + 1}" },
            pages = listOf(Page(id = pageId, name = "Main", rows = grid?.rows ?: 3, cols = grid?.cols ?: 5)),
        )
        if (edit(null) { it.copy(profiles = it.profiles + profile, activeProfile = pid) }) {
            state = state?.copy(pageIndex = 0, selected = null)
        }
    }

    private fun editProfile(key: String?, f: (Profile) -> Profile) {
        edit(key) { cfg ->
            val pi = profileIndex(cfg)
            val p = cfg.profiles.getOrNull(pi) ?: return@edit null
            cfg.copy(profiles = cfg.profiles.toMutableList().also { it[pi] = f(p) })
        }
    }

    fun renameProfile(name: String) = editProfile("profile-name") { it.copy(name = name.take(40)) }

    /** Apps that bring this profile up when they are in front on the PC, e.g. "obs64.exe". */
    fun setProfileApps(apps: List<String>) = editProfile("profile-apps") { p ->
        p.copy(apps = apps.map { it.trim().lowercase() }.filter { it.isNotEmpty() }.distinct())
    }

    fun deleteProfile() {
        val s = state ?: return
        if (s.draft.profiles.size <= 1) {
            say("The deck needs at least one profile")
            return
        }
        val gone = s.draft.activeProfile
        if (edit(null) { cfg ->
                val rest = cfg.profiles.filterNot { it.id == gone }
                cfg.copy(profiles = rest, activeProfile = rest.first().id)
            }
        ) {
            state = state?.copy(
                pageIndex = 0, selected = null,
                homeProfile = if (s.homeProfile == gone) state!!.draft.activeProfile else s.homeProfile,
            )
        }
    }

    /** Makes the edited profile the one the deck opens with. */
    fun makeHome() {
        val s = state ?: return
        if (s.homeProfile != s.draft.activeProfile) {
            state = s.copy(homeProfile = s.draft.activeProfile, dirty = true)
        }
    }

    fun setPageFolder(folder: Boolean) {
        editPage(null) { it.copy(folder = folder) }
    }
}
