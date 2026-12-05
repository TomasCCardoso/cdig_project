include(GrPython)

GR_PYTHON_INSTALL(
    FILES
    __init__.py
    pcap_writer.py
    wifi_pcap_sink.py
    DESTINATION ${GR_PYTHON_DIR}/gnuradio/wifi_extra
)
