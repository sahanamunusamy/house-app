def calculate_fsi(plot_width, plot_length, floors):
    plot_area = plot_width * plot_length
    FSI = 1.5  # assumed for academic purpose

    allowed_builtup = plot_area * FSI
    proposed_builtup = plot_area * floors

    if proposed_builtup <= allowed_builtup:
        return allowed_builtup, proposed_builtup, True
    else:
        return allowed_builtup, proposed_builtup, False