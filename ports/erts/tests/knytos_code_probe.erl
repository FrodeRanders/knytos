%% SPDX-License-Identifier: Apache-2.0
-module(knytos_code_probe).
-export([run/0, worker/2, boot_ready/1]).

run() ->
    try probe()
    catch Class:Reason:Stack ->
        erlang:display({beam_code_failure, Class, Reason, Stack}),
        erlang:halt(abort)
    end.

probe() ->
    process_flag(trap_exit, true),
    Files = knytos_code_image:files(),
    Path = "/capsule/lib/knytos-1/ebin",
    First = Path ++ "/knytos_code_payload.beam",
    Second = Path ++ "/knytos_code_second.beam",
    Bin1 = maps:get(First, Files),
    Bin2 = maps:get(Second, Files),
    %% Invalid images reject before process/name publication.
    {'EXIT',_} = catch erl_prim_loader:start_embedded(#{"/capsule/../bad" => Bin1}),
    {'EXIT',_} = catch erl_prim_loader:start_embedded(#{"/a" => Bin1, "/a/b" => Bin2}),
    %% Shared references exceed the logical image quota without requiring a
    %% separate megabyte allocation from this capsule's fixed native heap.
    Oversize = binary:copy(<<0>>, 16385),
    TooLarge = maps:from_list([{"/overflow/" ++ integer_to_list(N), Oversize}
                              || N <- lists:seq(1,64)]),
    {'EXIT',_} = catch erl_prim_loader:start_embedded(TooLarge),
    TooMany = TooLarge#{"/overflow/65" => <<>>},
    {'EXIT',_} = catch erl_prim_loader:start_embedded(TooMany),
    undefined = whereis(erl_prim_loader),
    {ok, Loader} = erl_prim_loader:start_embedded(Files),
    Loader = whereis(erl_prim_loader),
    ok = erl_prim_loader:set_path([Path]),
    {ok,[Path]} = erl_prim_loader:get_path(),
    {ok,Bin1,First} = erl_prim_loader:get_file("knytos_code_payload.beam"),
    {ok,Bin2} = erl_prim_loader:read_file(Second),
    {ok,["knytos_code_payload.beam","knytos_code_second.beam"]} =
        erl_prim_loader:list_dir(Path),
    error = erl_prim_loader:read_file(Path ++ "/../knytos_code_payload.beam"),
    error = erl_prim_loader:read_file("/unadmitted/anything.beam"),
    false = erlang:module_loaded(knytos_code_payload),
    false = erlang:module_loaded(knytos_code_second),
    Observer = self(),
    Id = {"Knytos native code server", "1"},
    Script = {script, Id,
        [{preLoaded, [init, erl_prim_loader, code_server]},
         {kernelProcess, code_server, {code_server, start_link, [["/capsule",embedded]]}},
         {apply, {init, run_on_load_handlers, []}},
         {apply, {?MODULE, boot_ready, [Observer]}},
         {progress, started}]},
    Init = spawn_link(fun() ->
        group_leader(self(), self()),
        init:boot_embedded([<<"-mode">>,<<"embedded">>,
                            <<"-cache_boot_paths">>,<<"false">>], Script, Observer)
    end),
    receive {init_registered,Init} -> ok
    after 2000 -> error(code_init_timeout) end,
    Parent0 = self(),
    {Watchdog,WatchRef} = spawn_monitor(fun() ->
        receive stop -> ok
        after 2000 ->
            lists:foreach(fun(Pid) when is_pid(Pid) ->
                erlang:display({beam_code_wait,Pid,
                    process_info(Pid,[status,current_function,message_queue_len,messages])});
                (_) -> ok
            end, [Parent0,Init,whereis(code_server),Loader]),
            erlang:halt(abort)
        end
    end),
    Boot = receive {code_boot_ready,Pid0} -> Pid0
           after 2000 -> error(code_boot_ready_timeout) end,
    BootRef = monitor(process, Boot),
    ok = init:notify_when_started(self()),
    Boot ! {release_code_boot,Observer},
    ok = init:wait_until_started(),
    receive {'DOWN',BootRef,process,Boot,normal} -> ok
    after 2000 -> error(code_boot_down_timeout) end,
    erlang:display({beam_code_phase, init_started}),
    {started,started} = init:get_status(),
    Code = whereis(code_server),
    true = is_pid(Code),
    Code = ets:info(code_server, owner),
    {links, Links} = process_info(Init, links),
    true = lists:member(Code, Links),
    erlang:display({beam_code_phase, metadata_ready}),
    embedded = code:get_mode(),
    erlang:display({beam_code_phase, mode_ready}),
    [Path] = code:get_path(),
    erlang:display({beam_code_phase, path_ready}),
    preloaded = code:which(erts_internal),
    First = code:which(knytos_code_payload),
    false = code:is_loaded(knytos_code_payload),
    {error,embedded} = code:ensure_loaded(knytos_code_payload),
    {error,nofile} = code:load_file(knytos_code_missing),
    error = code:get_object_code('outside/../image'),
    erlang:display({beam_code_phase, service_started}),
    {knytos_code_payload,Bin1,First} = code:get_object_code(knytos_code_payload),
    {module,knytos_code_payload} = code:load_file(knytos_code_payload),
    {file,First} = code:is_loaded(knytos_code_payload),
    {module,knytos_code_payload} = code:ensure_loaded(knytos_code_payload),
    {module,knytos_code_second} = code:load_binary(knytos_code_second, Second, Bin2),
    {file,Second} = code:is_loaded(knytos_code_second),
    erlang:display({beam_code_phase, modules_loaded}),
    %% Bound the live cohort to four under the current fixed native heap.
    lists:foreach(fun(Start) -> run_workers(Start, Start + 3) end,
                  [1,5,9,13,17,21,25,29]),
    true = lists:member({knytos_code_payload,First}, code:all_loaded()),
    true = lists:member({knytos_code_second,Second}, code:all_loaded()),
    true = is_process_alive(Code),
    true = is_process_alive(Loader),
    true = is_process_alive(Init),
    Watchdog ! stop,
    receive {'DOWN',WatchRef,process,Watchdog,normal} -> ok
    after 2000 -> error(code_watchdog_down_timeout) end,
    erlang:display({beam_code_phase, execution_pass}),
    erlang:display({knytos_beam_code,32,11440,752,loading_pass}),
    erlang:halt(abort).

run_workers(First, Last) ->
    Parent = self(),
    Workers = [{N,spawn_monitor(?MODULE, worker, [Parent,N])} || N <- lists:seq(First,Last)],
    lists:foreach(fun({N,{Pid,Ref}}) ->
        receive {code_result,Pid,N,Square,Added} ->
            Square = N * N,
            Added = N + 7,
            erlang:display({beam_code_result,N,Square,Added})
        after 2000 -> error({code_worker_timeout,N}) end,
        receive {'DOWN',Ref,process,Pid,normal} -> ok
        after 2000 -> error({code_worker_down_timeout,N}) end
    end, Workers).

worker(Parent, N) ->
    {from_code_path,N,Square} = knytos_code_payload:value(N),
    {from_binary,N,Added} = knytos_code_second:value(N),
    Parent ! {code_result,self(),N,Square,Added}.

%% Retain the real boot worker until the observer registers startup interest.
boot_ready(Observer) ->
    Observer ! {code_boot_ready,self()},
    receive {release_code_boot,Observer} -> ok
    after 2000 -> error(code_boot_release_timeout) end.
