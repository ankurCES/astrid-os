//! Draws for real if the test has a renderer, so a test can look at the screen. As on a real one
//! only what changed is drawn again, so whatever is forgotten can be seen.

use smithay::backend::allocator::Fourcc;
use smithay::backend::renderer::damage::OutputDamageTracker;
use smithay::backend::renderer::element::RenderElementStates;
use smithay::backend::renderer::gles::{GlesRenderer, GlesTexture};
use smithay::backend::renderer::{Bind as _, Color32F, ExportMem as _, Renderer as _};
use smithay::output::Output;
use smithay::utils::{Physical, Size};

use crate::niri::Niri;
use crate::render_helpers::{copy_framebuffer, create_texture, RenderCtx, RenderTarget};

pub struct Screen {
    size: Size<i32, Physical>,
    texture: GlesTexture,
    tracker: OutputDamageTracker,
}

/// The screen as rows of red, green, blue, alpha, without the pointer, and what is seen on it.
pub fn draw(
    renderer: &mut GlesRenderer,
    screen: &mut Option<Screen>,
    niri: &Niri,
    output: &Output,
) -> anyhow::Result<(Vec<u8>, RenderElementStates)> {
    let ctx = RenderCtx {
        renderer,
        target: RenderTarget::Output,
        xray: None,
    };
    let elements = niri.render_to_vec(ctx, output, false);

    let mode = output.current_mode();
    let size = mode.map_or_else(Default::default, |mode| mode.size);
    let screen = match screen.take().filter(|screen| screen.size == size) {
        Some(old) => screen.insert(old),
        None => screen.insert(Screen {
            size,
            texture: create_texture(renderer, size, Fourcc::Abgr8888)?,
            tracker: OutputDamageTracker::from_output(output),
        }),
    };
    let mut target = renderer.bind(&mut screen.texture)?;
    let black = Color32F::new(0., 0., 0., 1.);
    let res = (screen.tracker).render_output(renderer, &mut target, 1, &elements, black)?;
    let states = res.states;

    let copy = copy_framebuffer(renderer, &target, Fourcc::Abgr8888)?;
    let picture = renderer.map_texture(&copy)?.to_vec();
    drop((target, copy));
    // If nothing changes nothing is drawn, and nobody else gives the copies back.
    renderer.cleanup_texture_cache()?;
    Ok((picture, states))
}
